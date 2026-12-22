"""Downloads: labels for retraining (FR-19), all results of a scan, and the activity log."""
import csv
import io
import tempfile
import zipfile

from flask import Blueprint, Response, abort, request, send_file

from . import auth, images, queries
from .db import get_db, log

bp = Blueprint("export", __name__, url_prefix="/export")


def _safe_cell(value):
    """A cell starting with = + - @ runs as a formula in Excel. Text gets a leading quote; numbers stay."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _csv_text(header, rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(header)
    writer.writerows([_safe_cell(v) for v in row] for row in rows)
    return "\ufeff" + out.getvalue()  # the mark tells Excel this is UTF-8, so Arabic names survive


def _csv(name, header, rows):
    return Response(_csv_text(header, rows), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


COLUMNS = ("session_id", "simulated", "frame_id", "camera", "time_utc", "lat", "lon", "blurred", "model",
           "predicted_class", "confidence", "pin_now", "feedback", "label", "reviewer_role", "reviewed_at_utc")


def _row(d):
    # The role is enough to weigh an answer. Names stay on the dashboard.
    return (d["session_id"], d["simulated"], d["frame_id"], d["camera"], d["captured_at"], d["lat"], d["lon"], d["blurred"],
            d["model"], d["class"], d["confidence"], d["pin"] or "", d["feedback"] or "", d["label"] or "",
            d["reviewer_role"] or "", d["reviewed_at"] or "")


def _answered():
    orchard = request.args.get("orchard", type=int)
    if orchard is not None and orchard not in {o["id"] for o in queries.orchards()}:
        abort(404)
    return queries.find("confirmed", orchard_pk=orchard) + queries.find("rejected", orchard_pk=orchard)


@bp.get("/labels.csv")
def labels_csv():
    rows = _answered()
    log("exported", f"labels.csv, {len(rows)} rows")
    return _csv("labels.csv", COLUMNS, map(_row, rows))


@bp.get("/labels.zip")
def labels_zip():
    """scab/, other_disease/ and healthy/ folders: the layout YOLO classification training expects."""
    rows = _answered()
    file = tempfile.SpooledTemporaryFile(max_size=20 * 1024 * 1024)
    with zipfile.ZipFile(file, "w", zipfile.ZIP_STORED) as zf:  # photos are already compressed
        for d in rows:
            if d["image_path"]:
                path = images.path_of(d)
                if path.exists():
                    zf.write(path, f"{d['label']}/{d['session_id']}_{d['frame_id']}{path.suffix}")
        zf.writestr("labels.csv", _csv_text(COLUMNS, map(_row, rows)))
    log("exported", f"labels.zip, {len(rows)} rows")
    file.seek(0)
    return send_file(file, mimetype="application/zip", as_attachment=True, download_name="labels.zip")


@bp.get("/scan/<int:session_pk>.csv")
def scan_csv(session_pk):
    scan = queries.session_or_404(session_pk)
    rows = queries.find("all", session_pk=session_pk)
    log("exported", f"{scan['session_id']}.csv")
    return _csv(f"{scan['session_id']}.csv", COLUMNS, map(_row, rows))


@bp.get("/activity.csv")
@auth.needs("admin")
def activity_csv():
    rows = get_db().execute("SELECT at, who, action, detail FROM activity ORDER BY id").fetchall()
    return _csv("activity.csv", ("time_utc", "who", "action", "detail"), map(tuple, rows))
