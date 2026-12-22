"""Machine-readable routes: the scan upload, map data and photos."""
from flask import Blueprint, abort, current_app, g, request, send_file, url_for

from . import auth, images, places, queries, scan_import
from .db import get_db, get_setting, get_threshold, log, now_utc
from .i18n import clock, day, pct, t, tn

bp = Blueprint("api", __name__)


# ------------------------------------------------------------ upload (FR-09)
@bp.post("/api/scans")
def upload_scan():
    """Accepts the wearable (Authorization: Bearer <token>) or a logged-in person.

    Who is asking is settled first, before a single byte of the package is read.
    """
    device = auth.device_from_token()
    if device:
        actor = {"name": f"device:{device['device_id']}", "user_id": device["owner_id"],
                 "is_admin": False, "device_id": device["device_id"]}
    elif "Authorization" in request.headers:
        return {"error": "unknown or revoked device token"}, 401
    elif g.user is None:
        return {"error": "log in, or send a device token"}, 401
    elif "X-CSRF-Token" not in request.headers or not auth.csrf_ok():
        return {"error": "missing or wrong CSRF token"}, 400
    elif g.user["must_change_password"] or not auth.can("upload"):
        return {"error": "your account may not upload scans"}, 403
    else:
        actor = {"name": f"user:{g.user['username']}", "user_id": g.user["id"],
                 "is_admin": g.user["role"] == "admin", "device_id": None}

    max_bytes = int(get_setting("max_upload_mb")) * 1024 * 1024
    request.max_content_length = max_bytes
    db = get_db()
    try:
        if "file" not in request.files:
            raise scan_import.ScanError("send the scan zip in a form field named 'file'")
        pk, frames, created = scan_import.import_scan(
            db, request.files["file"].stream, current_app.config["UPLOADS"], actor,
            current_app.config["TIMEZONE"], max_bytes)
    except scan_import.ScanError as e:
        log("scan_refused", str(e), who=actor["name"])
        return {"error": str(e)}, e.status

    if device:
        db.execute("UPDATE device SET last_seen_at = ? WHERE id = ?", (now_utc(), device["id"]))
    row = db.execute("SELECT session_id, orchard_id FROM session WHERE id = ?", (pk,)).fetchone()
    if created:
        log("scan_stored", f"{row['session_id']}: {frames} frames", who=actor["name"])
    return {"session_id": row["session_id"], "frames": frames, "status": "stored" if created else "already_stored",
            "url": url_for("pages.map_page", orchard=row["orchard_id"], scan=pk)}, 201 if created else 200


# ------------------------------------------------------------ map data (FR-10)
@bp.get("/api/scans/<int:session_pk>/map")
def map_data(session_pk):
    scan = queries.session_or_404(session_pk)
    frames = queries.session_detections(session_pk)
    pins = [f for f in frames if f["pin"]]
    spots = places.group(pins, frames)
    by_id = {p["id"]: p for p in pins}
    place_of = {i: spot["n"] for spot in spots for i in spot["ids"]}
    out = []
    for spot in spots:
        members = [by_id[i] for i in spot["ids"]]
        cover = next((m for m in members if m["has_image"]), None)
        answered = sum(m["feedback"] is not None for m in members)
        out.append({
            "n": spot["n"], "pin": spot["pin"], "red": spot["red"], "orange": spot["orange"], "ids": spot["ids"],
            "lat": round(spot["lat"], 7), "lon": round(spot["lon"], 7),
            "title": t("place.n", n=spot["n"]),
            "why": t("place.why", flagged=len(members), photos=spot["photos"]),
            "best": pct(spot["best"]), "done": answered == len(members),
            "answered": t("place.reviewed", n=answered) if answered else "",
            "img": url_for("api.photo_small", frame_pk=cover["frame_pk"]) if cover else None,
        })
    lost = sum(p["lat"] is None for p in pins)
    return {
        "threshold": get_threshold(),
        "red": sum(p["pin"] == "red" for p in pins), "orange": sum(p["pin"] == "orange" for p in pins),
        "sub": t("map.sub", photos=tn("n.photos", len(frames)), when=f"{day(scan['started_at'])}, {clock(scan['started_at'])}"),
        "places": out,
        "pins": [[p["id"], round(p["lat"], 7), round(p["lon"], 7), p["pin"], place_of[p["id"]]]
                 for p in pins if p["lat"] is not None],
        "track": places.track(frames),
        "strip": places.walk_strip(frames, place_of),
        "strip_ends": [clock(frames[0]["captured_at"]), clock(frames[-1]["captured_at"])] if frames else ["", ""],
        "no_gps": tn("n.nogps", lost) if lost else None,
    }


# ------------------------------------------------------------ photos
@bp.get("/photos/<int:frame_pk>")
def photo(frame_pk):
    return _send(queries.frame_or_404(frame_pk), images.path_of)


@bp.get("/photos/<int:frame_pk>/small")
def photo_small(frame_pk):
    return _send(queries.frame_or_404(frame_pk), images.small_path)


def _send(frame, find_path):
    if not frame["image_path"]:
        abort(404)
    try:
        path = find_path(frame)
        kind = "image/png" if path.suffix == ".png" else "image/jpeg"  # decided at upload, never by the sender
        response = send_file(path, mimetype=kind, conditional=True, max_age=3600)
    except FileNotFoundError:
        abort(404)
    response.headers["Cache-Control"] = "private, max-age=3600"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response
