"""
Orchard Scanner dashboard (Part 2, first version).

Receives scan packages from the wearable (or from tools/make_fake_scan.py),
stores them in SQLite and shows the results as pins on a map:
  red pin    = confidently predicted scab
  orange pin = "other disease", or any result below the confidence threshold
  no pin     = confidently healthy (still stored and counted)

Run:  python app.py      then open http://127.0.0.1:5000
"""
import json
import os
import re
import sqlite3
import zipfile
from datetime import datetime, timezone

from flask import Flask, abort, g, jsonify, render_template, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("ORCHARD_DB", os.path.join(BASE_DIR, "orchard.db"))
UPLOAD_DIR = os.environ.get("ORCHARD_UPLOADS", os.path.join(BASE_DIR, "uploads"))

DEFAULT_THRESHOLD = 0.90           # FR-06, chosen in Part 1 (section 9.3)
CLASSES = {"healthy", "scab", "other_disease"}
CAMERAS = {"chest_left", "chest_right", "head"}
SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
SAFE_IMAGE = re.compile(r"^images/([A-Za-z0-9_.-]{1,100}\.(?:jpg|jpeg|png))$", re.IGNORECASE)
MAX_UNZIPPED_BYTES = 1024 * 1024 * 1024   # refuse zip bombs (1 GB)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB per upload


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create tables and seed the disease information on first run."""
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    diseases = [
        ("scab", "Apple scab", "جرب التفاح",
         "Olive-green to dark brown, velvety spots on leaves and fruit, caused by the fungus Venturia inaequalis.",
         "Possible apple scab. Check the tree and confirm with an agronomist. "
         "General practice: rake and remove fallen leaves, prune for airflow, and follow your agronomist's spray programme. "
         "This is a screening result, not a diagnosis.",
         None, "Part 1 report, sections 2 and 3.10"),
        ("other_disease", "Other problem (needs review)", "مشكلة أخرى (بحاجة لمراجعة)",
         "Damage that is not scab, or a result the model is unsure about.",
         "Unknown or uncertain problem. Ask a specialist to look at this tree. "
         "This is a screening result, not a diagnosis.",
         None, "Part 1 report, section 9.3"),
        ("healthy", "Healthy", "سليم", "No visible symptoms.", "No action needed.", None, None),
    ]
    db.executemany(
        "INSERT OR IGNORE INTO disease (name, title_en, title_ar, description, advice_en, advice_ar, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)", diseases)
    db.execute("INSERT OR IGNORE INTO setting (key, value) VALUES ('threshold', ?)", (str(DEFAULT_THRESHOLD),))
    db.commit()
    db.close()


def get_threshold():
    row = get_db().execute("SELECT value FROM setting WHERE key = 'threshold'").fetchone()
    return float(row["value"]) if row else DEFAULT_THRESHOLD


def pin_for(cls, confidence, threshold):
    """Pin rule from the Part 1 report (section 9.3)."""
    if cls == "other_disease" or confidence < threshold:
        return "orange"
    if cls == "scab":
        return "red"
    return None  # confidently healthy


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- upload
class ScanError(ValueError):
    pass


def _require(obj, key, kind):
    if key not in obj:
        raise ScanError(f"missing field '{key}'")
    value = obj[key]
    if kind is float:
        if not isinstance(value, (int, float)):
            raise ScanError(f"field '{key}' must be a number")
        return float(value)
    if not isinstance(value, kind):
        raise ScanError(f"field '{key}' has the wrong type")
    return value


def import_scan_zip(file_storage):
    """Validate a scan package (zip with scan.json + images/) and store it."""
    try:
        zf = zipfile.ZipFile(file_storage)
    except zipfile.BadZipFile:
        raise ScanError("the upload is not a valid zip file")

    with zf:
        names = {info.filename: info for info in zf.infolist()}
        if "scan.json" not in names:
            raise ScanError("scan.json is missing from the zip")
        if sum(info.file_size for info in zf.infolist()) > MAX_UNZIPPED_BYTES:
            raise ScanError("the zip is too large once unpacked")
        try:
            scan = json.loads(zf.read("scan.json").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ScanError("scan.json is not valid JSON")

        sess = _require(scan, "session", dict)
        session_id = _require(sess, "session_id", str)
        orchard_id = _require(sess, "orchard_id", str)
        device_id = _require(sess, "device_id", str)
        for label, value in (("session_id", session_id), ("orchard_id", orchard_id), ("device_id", device_id)):
            if not SAFE_ID.match(value):
                raise ScanError(f"{label} may only contain letters, digits, '_', '-' and '.'")
        started_at = _require(sess, "started_at", str)
        threshold = _require(sess, "threshold", float)
        frames = _require(scan, "frames", list)
        if not frames:
            raise ScanError("the scan has no frames")

        db = get_db()
        if db.execute("SELECT 1 FROM session WHERE session_id = ?", (session_id,)).fetchone():
            raise ScanError(f"session '{session_id}' was already uploaded")

        # Check every frame before writing anything.
        rows = []
        for i, fr in enumerate(frames):
            if not isinstance(fr, dict):
                raise ScanError(f"frame {i} is not an object")
            fid = str(_require(fr, "frame_id", (str, int)))
            if not SAFE_ID.match(fid):
                raise ScanError(f"frame {i}: bad frame_id")
            camera = _require(fr, "camera", str)
            if camera not in CAMERAS:
                raise ScanError(f"frame {fid}: camera must be one of {sorted(CAMERAS)}")
            pred = _require(fr, "prediction", dict)
            cls = _require(pred, "class", str)
            if cls not in CLASSES:
                raise ScanError(f"frame {fid}: class must be one of {sorted(CLASSES)}")
            conf = _require(pred, "confidence", float)
            if not 0.0 <= conf <= 1.0:
                raise ScanError(f"frame {fid}: confidence must be between 0 and 1")
            lat, lon = fr.get("lat"), fr.get("lon")
            if lat is not None and not (isinstance(lat, (int, float)) and -90 <= lat <= 90):
                raise ScanError(f"frame {fid}: bad latitude")
            if lon is not None and not (isinstance(lon, (int, float)) and -180 <= lon <= 180):
                raise ScanError(f"frame {fid}: bad longitude")
            image = fr.get("image")
            image_name = None
            if image is not None:
                m = SAFE_IMAGE.match(str(image))
                if not m or image not in names:
                    raise ScanError(f"frame {fid}: image '{image}' is missing or has an unsafe name")
                image_name = m.group(1)
            rows.append((fid, camera, _require(fr, "time", str), lat, lon, image, image_name,
                         bool(fr.get("blurred", False)), cls, conf))

        # Everything is valid: copy images, then write the database rows.
        session_dir = os.path.join(UPLOAD_DIR, session_id)
        os.makedirs(session_dir, exist_ok=True)
        for (_fid, _cam, _t, _lat, _lon, image, image_name, *_rest) in rows:
            if image_name:
                with open(os.path.join(session_dir, image_name), "wb") as out:
                    out.write(zf.read(image))

    if not db.execute("SELECT 1 FROM orchard WHERE orchard_id = ?", (orchard_id,)).fetchone():
        lats = [r[3] for r in rows if r[3] is not None]
        lons = [r[4] for r in rows if r[4] is not None]
        db.execute("INSERT INTO orchard (orchard_id, name, location, center_lat, center_lon) VALUES (?, ?, ?, ?, ?)",
                   (orchard_id, sess.get("orchard_name") or orchard_id, sess.get("location"),
                    sum(lats) / len(lats) if lats else None, sum(lons) / len(lons) if lons else None))
    db.execute(
        "INSERT INTO session (session_id, orchard_id, device_id, started_at, ended_at, model_name, threshold, uploaded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (session_id, orchard_id, device_id, started_at, sess.get("ended_at"), sess.get("model"), threshold, now_iso()))
    for (fid, camera, t, lat, lon, _image, image_name, blurred, cls, conf) in rows:
        frame_id = f"{session_id}/{fid}"
        db.execute(
            "INSERT INTO frame (frame_id, session_id, camera, captured_at, lat, lon, image_path, blurred) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (frame_id, session_id, camera, t, lat, lon, f"{session_id}/{image_name}" if image_name else None, int(blurred)))
        db.execute("INSERT INTO detection (frame_id, class, confidence) VALUES (?, ?, ?)", (frame_id, cls, conf))
    db.commit()
    return session_id, len(rows)


# ---------------------------------------------------------------- pages
KEYS_PATH = os.path.join(BASE_DIR, "map_keys.json")


def map_keys():
    """Optional API keys for extra satellite layers (see README, 'Sharper satellite maps')."""
    try:
        with open(KEYS_PATH, encoding="utf-8") as f:
            keys = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: v.strip() for k, v in keys.items() if k in ("mapbox", "maptiler") and isinstance(v, str) and v.strip()}


@app.route("/")
def index():
    return render_template("index.html", map_keys=map_keys())


@app.route("/uploads/<path:path>")
def uploads(path):
    return send_from_directory(UPLOAD_DIR, path)  # refuses paths outside UPLOAD_DIR


# ---------------------------------------------------------------- API
@app.post("/api/scans")
def upload_scan():
    if "file" not in request.files:
        return jsonify(error="send the scan zip in a form field named 'file'"), 400
    try:
        session_id, n = import_scan_zip(request.files["file"])
    except ScanError as e:
        get_db().rollback()
        return jsonify(error=str(e)), 400
    return jsonify(session_id=session_id, frames=n), 201


@app.get("/api/orchards")
def list_orchards():
    rows = get_db().execute("SELECT * FROM orchard ORDER BY name").fetchall()
    return jsonify([dict(r) for r in rows])


@app.get("/api/sessions")
def list_sessions():
    orchard_id = request.args.get("orchard_id")
    sql = ("SELECT s.*, COUNT(f.frame_id) AS frames FROM session s "
           "LEFT JOIN frame f ON f.session_id = s.session_id ")
    args = []
    if orchard_id:
        sql += "WHERE s.orchard_id = ? "
        args.append(orchard_id)
    sql += "GROUP BY s.session_id ORDER BY s.started_at DESC"
    return jsonify([dict(r) for r in get_db().execute(sql, args).fetchall()])


def _detection_rows(where, args):
    sql = ("SELECT d.detection_id, d.class, d.confidence, d.feedback, f.frame_id, f.session_id, f.camera, "
           "f.captured_at, f.lat, f.lon, f.image_path, f.blurred "
           "FROM detection d JOIN frame f ON f.frame_id = d.frame_id " + where)
    return get_db().execute(sql, args).fetchall()


@app.get("/api/detections")
def list_detections():
    """Pins for one session (or all sessions of an orchard)."""
    session_id = request.args.get("session_id")
    orchard_id = request.args.get("orchard_id")
    if session_id:
        rows = _detection_rows("WHERE f.session_id = ?", [session_id])
    elif orchard_id:
        rows = _detection_rows("JOIN session s ON s.session_id = f.session_id WHERE s.orchard_id = ?", [orchard_id])
    else:
        return jsonify(error="give session_id or orchard_id"), 400
    threshold = get_threshold()
    summary = {"frames": len(rows), "red": 0, "orange": 0, "no_pin": 0, "rejected": 0}
    pins = []
    for r in rows:
        pin = pin_for(r["class"], r["confidence"], threshold)
        if r["feedback"] == "rejected":
            summary["rejected"] += 1
            pin = None
        if pin is None:
            summary["no_pin"] += 1
            continue
        summary[pin] += 1
        if r["lat"] is None or r["lon"] is None:
            continue
        item = dict(r)
        item["pin"] = pin
        item["image_url"] = f"/uploads/{r['image_path']}" if r["image_path"] else None
        pins.append(item)
    return jsonify(threshold=threshold, summary=summary, pins=pins)


@app.get("/api/detections/<int:detection_id>")
def detection_detail(detection_id):
    rows = _detection_rows("WHERE d.detection_id = ?", [detection_id])
    if not rows:
        abort(404)
    item = dict(rows[0])
    item["pin"] = pin_for(item["class"], item["confidence"], get_threshold())
    item["image_url"] = f"/uploads/{item['image_path']}" if item["image_path"] else None
    info_key = "other_disease" if item["pin"] == "orange" else item["class"]
    info = get_db().execute("SELECT * FROM disease WHERE name = ?", (info_key,)).fetchone()
    item["info"] = dict(info) if info else None
    return jsonify(item)


@app.post("/api/detections/<int:detection_id>/feedback")
def detection_feedback(detection_id):
    value = (request.get_json(silent=True) or {}).get("feedback")
    if value not in ("confirmed", "rejected", None):
        return jsonify(error="feedback must be 'confirmed', 'rejected' or null"), 400
    cur = get_db().execute("UPDATE detection SET feedback = ? WHERE detection_id = ?", (value, detection_id))
    if cur.rowcount == 0:
        abort(404)
    get_db().commit()
    return jsonify(detection_id=detection_id, feedback=value)


@app.route("/api/settings", methods=["GET", "POST"])
def settings():
    if request.method == "POST":
        value = (request.get_json(silent=True) or {}).get("threshold")
        if not isinstance(value, (int, float)) or not 0.5 <= value <= 0.99:
            return jsonify(error="threshold must be a number between 0.5 and 0.99"), 400
        get_db().execute("UPDATE setting SET value = ? WHERE key = 'threshold'", (str(float(value)),))
        get_db().commit()
    return jsonify(threshold=get_threshold())


init_db()

if __name__ == "__main__":
    # debug=True is for your laptop only; never expose the debug server on a network.
    app.run(host="127.0.0.1", port=5000, debug=True)
