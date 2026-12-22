"""Receive a scan package: check all of it, then store all of it, or store nothing.

Every upload is treated as hostile, even from the wearable. Nothing written by the sender
ever becomes part of a file path: folders and files are named by the server.
"""
import hashlib
import io
import json
import re
import secrets
import shutil
import time
import unicodedata
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image

from . import rules
from .db import now_utc, transaction

FORMAT_VERSION = 1
MAX_MANIFEST_BYTES = 64 * 1024 * 1024   # 28,800 frames need about 8 MB
MAX_FRAMES = 100_000
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000
MAX_UNPACKED_RATIO = 3                  # photos barely compress, so a real package never triples in size
SIMULATED_DEVICES = {"fake-generator"}  # tools/make_fake_scan.py

SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")       # no dots, so ".." is impossible
IMAGE_NAME = re.compile(r"images/[A-Za-z0-9][A-Za-z0-9_-]{0,99}\.(jpg|jpeg|png)", re.IGNORECASE)


class ScanError(Exception):
    """The package is not acceptable. The message is safe to show to the sender."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# ------------------------------------------------------------ checking single values
def _get(obj, key, where):
    if key not in obj:
        raise ScanError(f"{where}: '{key}' is missing")
    return obj[key]


def _id(obj, key, where):
    value = _get(obj, key, where)
    # fullmatch, not match with $: "$" would also accept a trailing line break.
    if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
        raise ScanError(f"{where}: '{key}' must be 1 to 64 letters, digits, '-' or '_', starting with a letter or digit")
    return value


def _number(value, low, high, name, where):
    # bool is a kind of int in Python, and NaN fails every comparison, so both are refused here.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ScanError(f"{where}: '{name}' must be a number from {low} to {high}")
    return float(value)


def _text(value, name, where, limit=100):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ScanError(f"{where}: '{name}' must be text")
    # Drop control characters, invisible direction marks and broken Unicode (categories C*).
    value = "".join(c for c in value if not unicodedata.category(c).startswith("C")).strip()
    if len(value) > limit:
        raise ScanError(f"{where}: '{name}' is longer than {limit} characters")
    return value or None


def parse_time(value, name, where, local_zone):
    """ISO 8601 to UTC text. A time without a zone is read as orchard-local time."""
    if not isinstance(value, str) or len(value) > 40 or "T" not in value:
        raise ScanError(f"{where}: '{name}' must be a time like 2027-04-10T09:15:00")
    try:
        t = datetime.fromisoformat(value)
        if t.tzinfo is None:
            t = t.replace(tzinfo=ZoneInfo(local_zone))
        t = t.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise ScanError(f"{where}: '{name}' is not a real date and time") from None
    # A Raspberry Pi without network or clock battery starts in the past. Say so clearly.
    if not datetime(2020, 1, 1, tzinfo=timezone.utc) <= t <= datetime.now(timezone.utc) + timedelta(days=2):
        raise ScanError(f"{where}: '{name}' is far in the past or the future; check the clock of the device")
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------ checking the package
def open_package(stream, max_upload_bytes):
    """Open the zip and check its table of contents before unpacking anything."""
    try:
        zf = zipfile.ZipFile(stream)
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError):
        raise ScanError("the upload is not a readable zip file") from None
    entries = {}
    total = 0
    for info in zf.infolist():
        if info.filename in entries:
            raise ScanError("the zip contains the same file name twice")
        if info.flag_bits & 0x1:
            raise ScanError("the zip is password-protected")
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ScanError("the zip uses an unsupported compression method")
        entries[info.filename] = info
        total += info.file_size
    if len(entries) > MAX_FRAMES + 10:
        raise ScanError("the zip contains too many files")
    if total > max_upload_bytes * MAX_UNPACKED_RATIO:
        raise ScanError("the zip is too large once unpacked", 413)
    return zf, entries, total


def _read(zf, info, limit, what):
    if info.file_size > limit:
        raise ScanError(f"{what} is too large")
    try:
        return zf.read(info)  # zipfile stops at file_size and checks the CRC
    except Exception:  # damaged data can raise zlib.error, BadZipFile, EOFError and others
        raise ScanError(f"{what} is damaged inside the zip") from None


def read_manifest(zf, entries):
    if "scan.json" not in entries:
        raise ScanError("scan.json is missing from the zip")
    raw = _read(zf, entries["scan.json"], MAX_MANIFEST_BYTES, "scan.json")
    try:
        scan = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ScanError("scan.json is not valid JSON") from None
    if not isinstance(scan, dict):
        raise ScanError("scan.json must contain an object")
    if scan.get("format_version") != FORMAT_VERSION or isinstance(scan["format_version"], bool):
        raise ScanError(f"this dashboard understands format_version {FORMAT_VERSION} only")
    return scan, hashlib.sha256(raw).hexdigest()


def check_session(scan, local_zone):
    s = _get(scan, "session", "scan.json")
    if not isinstance(s, dict):
        raise ScanError("scan.json: 'session' must be an object")
    out = {
        "session_id": _id(s, "session_id", "session"),
        "orchard_id": _id(s, "orchard_id", "session"),
        "device_id": _id(s, "device_id", "session"),
        "orchard_name": _text(s.get("orchard_name"), "orchard_name", "session"),
        "model": _text(s.get("model"), "model", "session"),
        "threshold": _number(_get(s, "threshold", "session"), 0, 1, "threshold", "session"),
        "started_at": parse_time(_get(s, "started_at", "session"), "started_at", "session", local_zone),
        "ended_at": None,
    }
    if s.get("ended_at") is not None:
        out["ended_at"] = parse_time(s["ended_at"], "ended_at", "session", local_zone)
        if out["ended_at"] < out["started_at"]:
            raise ScanError("session: 'ended_at' is before 'started_at'")
    return out


def check_frames(scan, entries, local_zone):
    frames = _get(scan, "frames", "scan.json")
    if not isinstance(frames, list) or not frames:
        raise ScanError("scan.json: 'frames' must be a list with at least one frame")
    if len(frames) > MAX_FRAMES:
        raise ScanError(f"a scan can have at most {MAX_FRAMES} frames")
    seen_ids, seen_images, out = set(), set(), []
    for i, f in enumerate(frames):
        where = f"frame number {i + 1}"
        if not isinstance(f, dict):
            raise ScanError(f"{where} must be an object")
        frame_id = _id(f, "frame_id", where)
        where = f"frame {frame_id}"
        if frame_id in seen_ids:
            raise ScanError(f"{where} appears twice")
        seen_ids.add(frame_id)
        if f.get("camera") not in rules.CAMERAS:
            raise ScanError(f"{where}: 'camera' must be one of {', '.join(rules.CAMERAS)}")

        p = _get(f, "prediction", where)
        if not isinstance(p, dict) or p.get("class") not in rules.CLASSES:
            raise ScanError(f"{where}: 'class' must be one of {', '.join(rules.CLASSES)}")
        confidence = _number(_get(p, "confidence", where), 0, 1, "confidence", where)

        lat, lon = f.get("lat"), f.get("lon")
        if (lat is None) != (lon is None):
            raise ScanError(f"{where}: give both 'lat' and 'lon', or neither")
        if lat is not None:
            lat, lon = _number(lat, -90, 90, "lat", where), _number(lon, -180, 180, "lon", where)

        image = f.get("image")
        if image is not None:
            if not isinstance(image, str) or not IMAGE_NAME.fullmatch(image):
                raise ScanError(f"{where}: 'image' must look like images/f00001.jpg")
            if image not in entries:
                raise ScanError(f"{where}: its image is not in the zip")
            # Otherwise one large photo listed 100,000 times would fill the disk.
            if image in seen_images:
                raise ScanError(f"{where}: its image is already used by another frame")
            seen_images.add(image)

        blurred = f.get("blurred", False)
        if not isinstance(blurred, bool):
            raise ScanError(f"{where}: 'blurred' must be true or false")
        out.append({
            "frame_id": frame_id, "camera": f["camera"], "lat": lat, "lon": lon, "image": image,
            "captured_at": parse_time(_get(f, "time", where), "time", where, local_zone),
            "blurred": blurred, "class": p["class"], "confidence": confidence,
        })
    return out


def check_image(data, where):
    """Return 'jpg' or 'png' if this really is a complete image, whatever its name says."""
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG")) as im:
            kind, (w, h) = im.format, im.size
            if w * h > MAX_IMAGE_PIXELS:
                raise ScanError(f"{where}: its image has too many pixels")
            im.draft("RGB", (max(1, w // 8), max(1, h // 8)))  # decode JPEG at 1/8 size: much faster
            im.load()  # fails on truncated or corrupt data
    except ScanError:
        raise
    except Exception:  # Pillow raises many different errors on hostile input
        raise ScanError(f"{where}: its image is not a complete JPEG or PNG") from None
    return "jpg" if kind == "JPEG" else "png"


# ------------------------------------------------------------ storing
def import_scan(db, stream, uploads, actor, local_zone, max_upload_bytes):
    """Check and store one package. Returns (session row id, number of frames, created).

    actor: {'name': who for the log, 'user_id': owner, 'is_admin': bool, 'device_id': str or None}
    """
    zf, entries, total = open_package(stream, max_upload_bytes)
    with zf:
        scan, manifest_hash = read_manifest(zf, entries)
        session = check_session(scan, local_zone)
        if actor["device_id"] is not None and session["device_id"] != actor["device_id"]:
            raise ScanError("the device_id in scan.json does not belong to this device token", 403)

        orchard_pk = _allowed_orchard(db, session["orchard_id"], actor)
        existing = _already_stored(db, session["session_id"], manifest_hash, orchard_pk)
        if existing:
            return existing["id"], existing["frames"], False

        frames = check_frames(scan, entries, local_zone)

        uploads = Path(uploads)
        uploads.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(uploads).free < total + 200 * 1024 * 1024:
            raise ScanError("the server does not have enough free disk space", 507)

        # Photos go to a temporary folder first. It only gets its final name if everything worked.
        staging = uploads / f".incoming-{secrets.token_hex(8)}"
        staging.mkdir()
        final = None
        try:
            for n, f in enumerate(frames, 1):
                f["file"] = None
                if f["image"]:
                    where = f"frame {f['frame_id']}"
                    data = _read(zf, entries[f["image"]], MAX_IMAGE_BYTES, f"{where}: its image")
                    f["file"] = f"{n:06d}.{check_image(data, where)}"
                    (staging / f["file"]).write_bytes(data)

            with transaction(db):
                # Check again inside the transaction: the same scan may have arrived twice at once.
                orchard_pk = _allowed_orchard(db, session["orchard_id"], actor)
                existing = _already_stored(db, session["session_id"], manifest_hash, orchard_pk)
                if existing:
                    return existing["id"], existing["frames"], False
                pk = _insert(db, session, frames, orchard_pk, manifest_hash, actor)
                final = uploads / str(pk)
                if final.exists():  # left over from a crash between rename and commit
                    shutil.rmtree(final)
                _rename(staging, final)
            final = None  # committed: keep the photos
            return pk, len(frames), True
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            if final is not None:
                shutil.rmtree(final, ignore_errors=True)


def _rename(source, target):
    """Windows refuses to rename a folder while a virus scanner still has a new file open: try again."""
    for attempt in range(20):
        try:
            source.rename(target)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.1)


def _allowed_orchard(db, orchard_id, actor):
    """The orchard's row id, or None if it is new. Refuse someone else's orchard."""
    row = db.execute("SELECT id FROM orchard WHERE orchard_id = ?", (orchard_id,)).fetchone()
    if row is None:
        return None
    if not actor["is_admin"] and not db.execute(
            "SELECT 1 FROM orchard_access WHERE user_id = ? AND orchard_id = ?", (actor["user_id"], row["id"])).fetchone():
        raise ScanError("you may not add scans to this orchard", 403)
    return row["id"]


def _already_stored(db, session_id, manifest_hash, orchard_pk):
    if db.execute("SELECT 1 FROM deleted_session WHERE session_id = ?", (session_id,)).fetchone():
        raise ScanError("this scan was deleted on the dashboard and is not accepted again", 410)
    row = db.execute("SELECT s.id, s.manifest_hash, s.orchard_id, "
                     "(SELECT COUNT(*) FROM frame f WHERE f.session_id = s.id) AS frames "
                     "FROM session s WHERE s.session_id = ?", (session_id,)).fetchone()
    if row and (row["manifest_hash"] != manifest_hash or row["orchard_id"] != orchard_pk):
        raise ScanError("a different scan with this session_id is already stored", 409)
    return row


def _insert(db, session, frames, orchard_pk, manifest_hash, actor):
    if orchard_pk is None:
        orchard_pk = db.execute(
            "INSERT INTO orchard (orchard_id, name, created_at) VALUES (?, ?, ?)",
            (session["orchard_id"], session["orchard_name"] or session["orchard_id"], now_utc())).lastrowid
        db.execute("INSERT INTO orchard_access VALUES (?, ?)", (actor["user_id"], orchard_pk))
    pk = db.execute(
        "INSERT INTO session (session_id, orchard_id, device_id, started_at, ended_at, model, device_threshold, "
        "simulated, manifest_hash, uploaded_at, uploaded_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (session["session_id"], orchard_pk, session["device_id"], session["started_at"], session["ended_at"],
         session["model"], session["threshold"], int(session["device_id"] in SIMULATED_DEVICES),
         manifest_hash, now_utc(), actor["name"])).lastrowid
    for f in frames:
        frame_pk = db.execute(
            "INSERT INTO frame (session_id, frame_id, camera, captured_at, lat, lon, image_path, blurred) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (pk, f["frame_id"], f["camera"], f["captured_at"], f["lat"], f["lon"],
             f"{pk}/{f['file']}" if f["file"] else None, int(f["blurred"]))).lastrowid
        db.execute("INSERT INTO detection (frame_id, class, confidence) VALUES (?, ?, ?)",
                   (frame_pk, f["class"], f["confidence"]))
    return pk


def remove_leftovers(uploads):
    """Delete half-finished uploads after a crash. Called once, before the server starts."""
    for folder in Path(uploads).glob(".incoming-*"):
        shutil.rmtree(folder, ignore_errors=True)
