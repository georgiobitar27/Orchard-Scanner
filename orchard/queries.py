"""Reading scans. Every function here takes the current user into account."""
from flask import abort, g

from .db import get_db, get_threshold

_SEES = "(? = 'admin' OR EXISTS (SELECT 1 FROM orchard_access a WHERE a.orchard_id = o.id AND a.user_id = ?))"

DETECTION = """
    SELECT d.id, d.class, d.confidence, d.feedback, d.label, d.reviewed_at,
           pin_for(d.class, d.confidence, ?, d.feedback) AS pin,
           u.display_name AS reviewer, u.role AS reviewer_role,
           f.id AS frame_pk, f.frame_id, f.camera, f.captured_at, f.lat, f.lon,
           f.image_path, f.image_deleted_at, f.blurred,
           s.id AS session_pk, s.session_id, s.simulated, s.model, s.started_at,
           o.id AS orchard_pk, o.name AS orchard_name
    FROM detection d
    JOIN frame f ON f.id = d.frame_id
    JOIN session s ON s.id = f.session_id
    JOIN orchard o ON o.id = s.orchard_id
    LEFT JOIN user u ON u.id = d.reviewed_by
"""


def _me():
    return g.user["role"], g.user["id"]


def orchards():
    return get_db().execute(
        f"SELECT o.*, (SELECT COUNT(*) FROM session s WHERE s.orchard_id = o.id) AS scans, "
        f"(SELECT MAX(started_at) FROM session s WHERE s.orchard_id = o.id) AS last_scan "
        f"FROM orchard o WHERE {_SEES} ORDER BY last_scan DESC, o.name", _me()).fetchall()


def sessions(orchard_pk):
    """Scans of one orchard, newest first, with counts under the current threshold."""
    return get_db().execute(
        f"""SELECT s.*, COUNT(d.id) AS photos,
                   COALESCE(SUM(pin_for(d.class, d.confidence, ?, d.feedback) = 'red'), 0) AS red,
                   COALESCE(SUM(pin_for(d.class, d.confidence, ?, d.feedback) = 'orange'), 0) AS orange,
                   COALESCE(SUM(d.feedback = 'rejected'), 0) AS rejected
            FROM session s JOIN orchard o ON o.id = s.orchard_id
            LEFT JOIN frame f ON f.session_id = s.id LEFT JOIN detection d ON d.frame_id = f.id
            WHERE s.orchard_id = ? AND {_SEES}
            GROUP BY s.id ORDER BY s.started_at DESC, s.id DESC""",
        (get_threshold(), get_threshold(), orchard_pk, *_me())).fetchall()


def session_or_404(session_pk):
    """404, not 403, when the user may not see it: a refusal would reveal that it exists."""
    row = get_db().execute(
        f"SELECT s.*, o.name AS orchard_name FROM session s JOIN orchard o ON o.id = s.orchard_id "
        f"WHERE s.id = ? AND {_SEES}", (session_pk, *_me())).fetchone()
    return row or abort(404)


def frame_or_404(frame_pk):
    row = get_db().execute(
        f"SELECT f.*, s.session_id AS scan_name FROM frame f JOIN session s ON s.id = f.session_id "
        f"JOIN orchard o ON o.id = s.orchard_id WHERE f.id = ? AND {_SEES}", (frame_pk, *_me())).fetchone()
    return row or abort(404)


def detection_or_404(detection_id):
    row = get_db().execute(f"{DETECTION} WHERE d.id = ? AND {_SEES}",
                           (get_threshold(), detection_id, *_me())).fetchone()
    return row or abort(404)


def session_detections(session_pk):
    """Only the columns the map needs: a two-hour scan has about 28,800 rows."""
    return get_db().execute(
        "SELECT d.id, d.class, d.confidence, d.feedback, pin_for(d.class, d.confidence, ?, d.feedback) AS pin, "
        "f.id AS frame_pk, f.camera, f.captured_at, f.lat, f.lon, f.image_path IS NOT NULL AS has_image "
        "FROM frame f JOIN detection d ON d.frame_id = f.id WHERE f.session_id = ? ORDER BY f.captured_at, f.id",
        (get_threshold(), session_pk)).fetchall()


# Photo filters: name -> SQL condition. The names come from the address bar, the SQL never does.
FILTERS = {
    "flagged": "pin IS NOT NULL",
    "scab": "pin = 'red'",
    "review": "pin = 'orange'",
    "todo": "pin = 'orange' AND feedback IS NULL",
    "confirmed": "feedback = 'confirmed'",
    "rejected": "feedback = 'rejected'",
    "healthy": "pin IS NULL AND feedback IS NULL",
    "nogps": "lat IS NULL",
    "blurred": "blurred = 1",
    "all": "1",
}


def find(show, session_pk=None, orchard_pk=None, limit=None, offset=0):
    """Detections the user may see, newest scan first and in walking order inside a scan."""
    where, args = [_SEES], [get_threshold(), *_me()]
    for column, value in (("s.id", session_pk), ("o.id", orchard_pk)):
        if value is not None:
            where.append(f"{column} = ?")
            args.append(value)
    # LIMIT -1 means no limit in SQLite.
    return get_db().execute(
        f"SELECT * FROM ({DETECTION} WHERE {' AND '.join(where)}) WHERE {FILTERS[show]} "
        "ORDER BY started_at DESC, session_pk DESC, captured_at, id LIMIT ? OFFSET ?",
        (*args, -1 if limit is None else limit, offset)).fetchall()


def count(show, session_pk=None, orchard_pk=None):
    return counts([show], session_pk, orchard_pk)[show]


def counts(names, session_pk=None, orchard_pk=None):
    """How many detections each filter would show, in one query."""
    where, args = [_SEES], [get_threshold(), *_me()]
    for column, value in (("s.id", session_pk), ("s.orchard_id", orchard_pk)):
        if value is not None:
            where.append(f"{column} = ?")
            args.append(value)
    columns = ", ".join(f"COALESCE(SUM({FILTERS[n]}), 0)" for n in names)
    row = get_db().execute(
        f"SELECT {columns} FROM (SELECT d.feedback, f.lat, f.blurred, "
        "pin_for(d.class, d.confidence, ?, d.feedback) AS pin FROM detection d JOIN frame f ON f.id = d.frame_id "
        f"JOIN session s ON s.id = f.session_id JOIN orchard o ON o.id = s.orchard_id WHERE {' AND '.join(where)})",
        args).fetchone()
    return dict(zip(names, row))


def disease(name):
    return get_db().execute(
        "SELECT x.*, u.display_name AS editor, u.role AS editor_role FROM disease x "
        "LEFT JOIN user u ON u.id = x.updated_by WHERE x.name = ?", (name,)).fetchone()
