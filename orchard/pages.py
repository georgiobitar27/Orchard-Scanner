"""The pages people see: map, review queue, photos, history, advice, upload."""
import json
import shutil
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import auth, images, places, queries, rules
from .db import get_db, get_setting, get_threshold, log, now_utc, transaction
from .i18n import LANGS, PLURAL, current_lang, t

bp = Blueprint("pages", __name__)
PAGE_SIZE = 48


def _pick_orchard(orchards):
    """The orchard in the address, or the most recently scanned one."""
    wanted = request.args.get("orchard", type=int)
    if wanted is None:
        return orchards[0] if orchards else None
    return next((o for o in orchards if o["id"] == wanted), None) or abort(404)


def _pick_scan(scans, name, default):
    wanted = request.args.get(name, type=int)
    if wanted is None:
        return default
    # The scan may belong to the previously selected orchard: fall back instead of failing.
    return next((s for s in scans if s["id"] == wanted), default)


def map_layers():
    """Which map pictures the browser may use, best first. The MapTiler key reaches the browser
    by design, so restrict it by origin in the MapTiler account."""
    layers = [
        {"id": "esri", "name": t("map.satellite"), "native": 17, "credit": "Imagery © Esri",
         "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"},
        {"id": "osm", "name": t("map.street"), "native": 19, "credit": "© OpenStreetMap contributors",
         "url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png"},
    ]
    try:
        key = json.loads(Path(current_app.config["MAP_KEYS"]).read_text(encoding="utf-8")).get("maptiler")
    except (OSError, ValueError, AttributeError):
        key = None
    if isinstance(key, str) and key.strip().isalnum():
        layers.insert(0, {"id": "maptiler", "name": t("map.satellite2"), "native": 18,
                          "credit": "© MapTiler © OpenStreetMap contributors",
                          "url": "https://api.maptiler.com/maps/satellite/256/{z}/{x}/{y}.jpg?key=" + key.strip()})
    return layers


def _map_text():
    keys = ("map.plan", "map.no_tiles", "map.no_position", "map.accuracy", "map.away", "map.away_km", "map.failed",
            "map.retry", "map.all_clear", "map.filtered", "map.nogps_link", "map.more", "photo.failed", "place.n", "place.photo_of", "answer.lost",
            "pin.red", "pin.orange", "lane.chest_left", "lane.chest_right", "lane.head")
    text = {k: t(k) for k in keys}
    text["n.places"] = PLURAL["n.places"][LANGS.index(current_lang())]
    return text


# ------------------------------------------------------------ map
@bp.get("/")
def map_page():
    orchards = queries.orchards()
    orchard = _pick_orchard(orchards)
    scans = queries.sessions(orchard["id"]) if orchard else []
    scan = _pick_scan(scans, "scan", scans[0] if scans else None)
    data = scan and {
        "url": url_for("api.map_data", session_pk=scan["id"]), "detection": url_for("pages.detection", detection_id=0),
        "no_gps_url": url_for("pages.photos", orchard=orchard["id"], scan=scan["id"], show="nogps"),
        "layers": map_layers(), "text": _map_text()}
    return render_template("map.html", orchards=orchards, orchard=orchard, scans=scans, scan=scan, page_data=data)


# ------------------------------------------------------------ one photo, answers (FR-11, FR-19)
def _detection_values(d):
    about = "scab" if d["pin"] == rules.RED or d["label"] == "scab" else "other_disease" if d["pin"] else None
    return {"d": d, "threshold": get_threshold(), "advice": queries.disease(about) if about else None}


@bp.get("/detections/<int:detection_id>")
def detection(detection_id):
    d = queries.detection_or_404(detection_id)
    template = "_detection.html" if "partial" in request.args else "detection.html"
    return render_template(template, queue=None, **_detection_values(d))


@bp.get("/review")
def review():
    """Uncertain photos nobody has answered yet, one at a time, in walking order."""
    orchard = request.args.get("orchard", type=int)
    waiting = [r["id"] for r in queries.find("todo", orchard_pk=orchard)]
    if not waiting:
        return render_template("review_done.html")
    after = request.args.get("after", type=int)
    position = waiting.index(after) + 1 if after in waiting else 0
    d = queries.detection_or_404(waiting[position % len(waiting)])
    return render_template("detection.html", queue=orchard or "all", left=len(waiting),
                           next_id=len(waiting) > 1, **_detection_values(d))


@bp.post("/detections/<int:detection_id>/answer")
def answer(detection_id):
    d = queries.detection_or_404(detection_id)
    label = request.form.get("label") or None
    if label is not None and label not in rules.CLASSES:
        abort(400)
    db, now = get_db(), now_utc()
    with transaction(db):
        db.execute("UPDATE detection SET label = ?, feedback = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?",
                   (label, rules.feedback_for(label), g.user["id"] if label else None, now if label else None, d["id"]))
        db.execute("INSERT INTO review_log (detection_id, user_id, label, at) VALUES (?, ?, ?, ?)",
                   (d["id"], g.user["id"], label, now))
    message = t("answer.saved" if label else "answer.removed")
    if auth.wants_json():
        d = queries.detection_or_404(detection_id)
        return {"message": message, "html": render_template("_detection.html", queue=None, **_detection_values(d))}
    flash(message, "ok")
    queue = request.form.get("queue")
    if queue:
        return redirect(url_for("pages.review", orchard=queue if queue.isdigit() else None))
    return redirect(url_for("pages.detection", detection_id=d["id"]))


@bp.post("/photos/<int:frame_pk>/delete")
@auth.needs("delete")
def delete_photo(frame_pk):
    """For example because it shows a person (NFR-14). The result itself stays."""
    frame = queries.frame_or_404(frame_pk)
    if frame["image_path"]:
        images.delete_files(frame)  # file first: if this fails, the database still points to it
        db = get_db()
        with transaction(db):
            db.execute("UPDATE frame SET image_path = NULL, image_deleted_at = ? WHERE id = ?", (now_utc(), frame_pk))
            log("photo_deleted", f"{frame['scan_name']}/{frame['frame_id']}")
    first = get_db().execute("SELECT MIN(id) FROM detection WHERE frame_id = ?", (frame_pk,)).fetchone()[0]
    if auth.wants_json():
        d = queries.detection_or_404(first)
        return {"message": t("photo.gone"), "html": render_template("_detection.html", queue=None, **_detection_values(d))}
    flash(t("photo.gone"), "ok")
    return redirect(url_for("pages.detection", detection_id=first))


@bp.get("/photos")
def photos():
    orchards = queries.orchards()
    orchard = _pick_orchard(orchards)
    if not orchard:
        return render_template("photos.html", orchard=None)
    scans = queries.sessions(orchard["id"])
    scan = _pick_scan(scans, "scan", None)
    show = request.args.get("show", "flagged")
    if show not in queries.FILTERS:
        abort(404)
    scope = {"session_pk": scan["id"] if scan else None, "orchard_pk": orchard["id"]}
    counts = queries.counts(queries.FILTERS, **scope)
    pages = max(1, -(-counts[show] // PAGE_SIZE))
    page = min(max(1, request.args.get("page", 1, type=int)), pages)
    return render_template(
        "photos.html", orchards=orchards, orchard=orchard, scans=scans, scan=scan, show=show, counts=counts,
        filters=queries.FILTERS, page=page, pages=pages,
        items=queries.find(show, limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE, **scope))


# ------------------------------------------------------------ history and comparison (FR-21)
@bp.get("/history")
def history():
    orchards = queries.orchards()
    orchard = _pick_orchard(orchards)
    if not orchard:
        return render_template("history.html", orchard=None, scans=[])
    scans = queries.sessions(orchard["id"])
    shares = [max(s["red"], s["orange"]) / s["photos"] for s in scans if s["photos"]]
    values = {"top_share": max(shares, default=0)}
    if len(scans) > 1:
        b = _pick_scan(scans, "b", scans[0])
        a = _pick_scan(scans, "a", scans[1])
        if a["started_at"] > b["started_at"]:
            a, b = b, a  # always earlier to later, whatever was picked
        sides = []
        for s in (a, b):
            frames = queries.session_detections(s["id"])
            sides += [places.group([f for f in frames if f["pin"]], frames), frames]
        changes = sorted(places.compare(*sides), key=lambda c: (c["new"] or c["old"])["n"])
        groups = {k: [c for c in changes if c["state"] == k]
                  for k in ("new", "both", "gone", "not_scanned_before", "not_rescanned")}
        values |= {"a": a, "b": b, "groups": groups, "page_data": {
            "layers": map_layers(), "text": _map_text(), "track": places.track(sides[3]),
            "changes": [{"state": c["state"], "n": p["n"], "pin": p["pin"], "lat": p["lat"], "lon": p["lon"],
                         "title": f"{t('place.n', n=p['n'])}: {t('compare.' + c['state'])}"}
                        for c in changes for p in [c["new"] or c["old"]]]}}
    return render_template("history.html", orchards=orchards, orchard=orchard, scans=scans, **values)


@bp.post("/scans/<int:session_pk>/delete")
@auth.needs("delete")
def delete_scan(session_pk):
    scan = queries.session_or_404(session_pk)
    db = get_db()
    with transaction(db):
        db.execute("INSERT OR IGNORE INTO deleted_session VALUES (?, ?)", (scan["session_id"], now_utc()))
        db.execute("DELETE FROM session WHERE id = ?", (session_pk,))  # frames, detections and answers follow
        log("scan_deleted", scan["session_id"])
    shutil.rmtree(Path(current_app.config["UPLOADS"]) / str(session_pk), ignore_errors=True)
    flash(t("scan.gone"), "ok")
    return redirect(url_for("pages.history", orchard=scan["orchard_id"]))


# ------------------------------------------------------------ advice (FR-17)
@bp.get("/advice")
def advice():
    return render_template("advice.html", items=[queries.disease("scab"), queries.disease("other_disease")])


@bp.route("/advice/<name>/edit", methods=["GET", "POST"])
@auth.needs("edit_advice")
def edit_advice(name):
    x = queries.disease(name) or abort(404)
    db, error, form = get_db(), None, x
    if request.method == "POST":
        form = {k: request.form.get(k, "").replace("\r\n", "\n").strip()[:4000] for k in ("advice_en", "advice_ar", "source")}
        if (form["advice_en"] or form["advice_ar"]) and not form["source"]:
            error = t("advice.need_source")
        else:
            with transaction(db):
                db.execute("UPDATE disease SET advice_en = ?, advice_ar = ?, source = ?, updated_by = ?, updated_at = ? "
                           "WHERE name = ?", (*form.values(), g.user["id"], now_utc(), name))
                db.execute("INSERT INTO advice_log (name, advice_en, advice_ar, source, user_id, at) VALUES (?, ?, ?, ?, ?, ?)",
                           (name, *form.values(), g.user["id"], now_utc()))
                log("advice_changed", name)
            flash(t("form.saved"), "ok")
            return redirect(url_for("pages.advice"))
    old = db.execute("SELECT a.*, u.display_name AS who FROM advice_log a JOIN user u ON u.id = a.user_id "
                     "WHERE a.name = ? ORDER BY a.id DESC LIMIT 20", (name,)).fetchall()
    return render_template("advice_edit.html", x=x, form=form, error=error, old=old), 400 if error else 200


@bp.get("/upload")
@auth.needs("upload")
def upload():
    return render_template("upload.html", max_mb=int(get_setting("max_upload_mb")))
