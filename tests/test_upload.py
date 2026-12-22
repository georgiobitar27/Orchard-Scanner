"""FR-09: only complete, correct packages are stored, and a refused one leaves nothing behind."""
import io
import json
import struct
import zipfile
from pathlib import Path

import pytest
from conftest import TOKENS, frame, jpeg, manifest, package

SAMPLES = sorted((Path(__file__).parent.parent / "samples").glob("*.zip"))


def nothing_stored(app, con):
    uploads = Path(app.config["UPLOADS"])
    files = [p for p in uploads.rglob("*")] if uploads.exists() else []
    rows = [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("orchard", "session", "frame", "detection")]
    return not files and rows == [0, 0, 0, 0]


def refused(app, con, reply, words, status=400):
    assert reply.status_code == status, reply.json
    assert words in reply.json["error"]
    assert nothing_stored(app, con)


def test_good_scan_is_stored(send, con, app):
    frames = [frame(1), frame(2, "healthy", 0.99), frame(3, lat=None, lon=None), frame(4, image=None), frame(5, blurred=True)]
    reply = send(package(manifest(frames)))
    assert reply.status_code == 201
    assert reply.json["frames"] == 5
    assert con.execute("SELECT COUNT(*) FROM detection").fetchone()[0] == 5
    assert len(list((Path(app.config["UPLOADS"]) / "1").iterdir())) == 4


def test_png_is_accepted_and_named_by_content(send, con):
    assert send(package(files={"images/f00001.jpg": jpeg(kind="PNG")})).status_code == 201
    assert con.execute("SELECT image_path FROM frame").fetchone()[0] == "1/000001.png"


# ------------------------------------------------------------ the five bugs of v0.1
@pytest.mark.parametrize("bad", ["..", ".", "../x", "a/b", "a\\b", "", "x" * 65, "scan-1\n", "C:", "-x", 7, None, "ü"])
@pytest.mark.parametrize("field", ["session_id", "orchard_id", "device_id"])
def test_v01_bug1_path_escape(send, app, con, field, bad):
    refused(app, con, send(package(manifest(**{field: bad}))), field)


def test_v01_bug2_duplicate_frame(send, app, con):
    refused(app, con, send(package(manifest([frame(1), frame(1)]))), "appears twice")


@pytest.mark.parametrize("data", [b"", b"MZ\x90 not an image", b"<script>alert(1)</script>", jpeg()[:-200],
                                  b"GIF89a" + b"\0" * 50])
def test_v01_bug3_images_are_checked(send, app, con, data):
    refused(app, con, send(package(files={"images/f00001.jpg": data})), "image")


@pytest.mark.parametrize("bad", ["garbage", "", 5, None, "2026-13-01T00:00:00", "2026-04-10", "1970-01-01T00:00:10",
                                 "2099-01-01T00:00:00", "0001-01-01T00:00:00+14:00"])
def test_v01_bug4_times_are_checked(send, app, con, bad):
    refused(app, con, send(package(manifest([frame(1, time=bad)]))), "time")


def test_v01_bug5_flagged_photos_without_gps_stay_visible(send, browser):
    send(package(manifest([frame(1, lat=None, lon=None), frame(2)])))
    b = browser("grower")
    data = b.get("/api/scans/1/map").json
    assert data["red"] == 2 and len(data["pins"]) == 1
    assert "1 flagged photo has no GPS" in data["no_gps"]
    assert data["strip"]["lanes"]["chest_left"][0][:2] == [1, 0]  # still on the walk strip
    assert "/detections/1" in b.get("/photos?show=nogps").text


# ------------------------------------------------------------ other bad values
@pytest.mark.parametrize("change, words", [
    ({"camera": "drone"}, "camera"), ({"camera": ["head"]}, "camera"),
    ({"prediction": {"class": "mites", "confidence": 0.9}}, "class"), ({"prediction": "scab"}, "class"),
    ({"prediction": {"class": "scab", "confidence": 1.01}}, "confidence"),
    ({"prediction": {"class": "scab", "confidence": True}}, "confidence"),
    ({"prediction": {"class": "scab", "confidence": "0.9"}}, "confidence"),
    ({"prediction": {"class": "scab", "confidence": float("nan")}}, "confidence"),
    ({"lat": 91}, "lat"), ({"lon": float("inf")}, "lon"), ({"lat": None}, "both"),
    ({"image": "../../evil.jpg"}, "image"), ({"image": "images/..jpg"}, "image"), ({"image": "images/a.exe"}, "image"),
    ({"image": "images/f00001.jpg\n"}, "image"), ({"blurred": "no"}, "blurred"), ({"frame_id": "../f"}, "frame_id"),
])
def test_bad_frames(send, app, con, change, words):
    files = {"images/f00001.jpg": jpeg()}
    refused(app, con, send(package(manifest([frame(1, **change)]), files)), words)


@pytest.mark.parametrize("raw, words", [
    ("{", "JSON"), ("[]", "object"), (b"\xff\xfe", "JSON"), ("[" * 200_000, "JSON"), ("{}", "format_version"),
    (json.dumps(manifest() | {"format_version": 2}), "format_version"), (json.dumps(manifest() | {"format_version": True}), "format_version"),
    (json.dumps(manifest() | {"session": []}), "session"), (json.dumps(manifest([])), "frames"),
    (json.dumps(manifest() | {"frames": {}}), "frames"), (json.dumps(manifest(["x"])), "object"),
    (json.dumps(manifest(ended_at="2026-04-10T08:00:00")), "ended_at"), (json.dumps(manifest(threshold=2)), "threshold"),
    (json.dumps(manifest(orchard_name="x" * 101)), "orchard_name"),
])
def test_bad_manifest(send, app, con, raw, words):
    refused(app, con, send(package(raw=raw)), words)


def test_missing_image_and_missing_manifest(send, app, con):
    refused(app, con, send(package(files={})), "not in the zip")
    out = io.BytesIO()
    zipfile.ZipFile(out, "w").close()
    refused(app, con, send(out.getvalue()), "scan.json")
    refused(app, con, send(b"not a zip"), "zip")


def test_one_image_cannot_be_reused_to_fill_the_disk(send, app, con):
    frames = [frame(1), frame(2, image="images/f00001.jpg")]
    refused(app, con, send(package(manifest(frames))), "already used")


def test_zip_bomb(send, app, con, browser):
    assert browser("admin").post("/settings/detection", {"threshold": 90, "max_upload_mb": 10}).status_code == 302
    bomb = package(files={"images/f00001.jpg": jpeg(), "images/zeros.jpg": b"\0" * 40 * 1024 * 1024})
    assert len(bomb) < 100_000
    refused(app, con, send(bomb), "unpacked", 413)


def test_huge_image_is_refused_before_decoding(send, app, con):
    small = jpeg(kind="PNG")
    # A PNG that claims 60,000 x 60,000 pixels: decoding it would need more than 10 GB.
    header = b"IHDR" + struct.pack(">II", 60_000, 60_000) + small[24:29]
    import zlib
    fake = small[:12] + header + struct.pack(">I", zlib.crc32(header)) + small[33:]
    refused(app, con, send(package(files={"images/f00001.jpg": fake})), "image")


def test_duplicate_names_inside_zip(send, app, con):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("scan.json", json.dumps(manifest([frame(1, image=None)])))
        with pytest.warns(UserWarning):
            zf.writestr("scan.json", json.dumps(manifest([frame(2, image=None)])))
    refused(app, con, send(out.getvalue()), "twice")


def test_one_bad_photo_among_many_removes_everything(send, app, con):
    scan = manifest([frame(n) for n in range(1, 6)])
    files = {f["image"]: jpeg() for f in scan["frames"]}
    files["images/f00005.jpg"] = b"broken"
    refused(app, con, send(package(scan, files)), "f00005")


def test_too_large_request(send, app, con, browser):
    browser("admin").post("/settings/detection", {"threshold": 90, "max_upload_mb": 10})
    assert send(b"x" * 11 * 1024 * 1024).status_code == 413
    assert nothing_stored(app, con)


# ------------------------------------------------------------ repeats
def test_repeat_upload_is_harmless(send, con, browser):
    data = package()
    assert send(data).status_code == 201
    browser("grower").post("/detections/1/answer", {"label": "healthy"})
    again = send(data)
    assert (again.status_code, again.json["status"]) == (200, "already_stored")
    assert con.execute("SELECT COUNT(*) FROM frame").fetchone()[0] == 1
    assert con.execute("SELECT label FROM detection").fetchone()[0] == "healthy"  # the answer survived


def test_same_id_with_other_contents_is_refused(send, con):
    send()
    assert send(package(manifest([frame(1, "healthy", 0.99)]))).status_code == 409
    assert con.execute("SELECT class FROM detection").fetchone()[0] == "scab"


def test_deleted_scan_does_not_come_back(send, browser, app):
    data = package()
    send(data)
    assert browser("grower").post("/scans/1/delete").status_code == 302
    assert not (Path(app.config["UPLOADS"]) / "1").exists()
    assert send(data).status_code == 410


def test_times_become_utc(send, con):
    send(package(manifest([frame(1, time="2026-04-10T09:00:00"), frame(2, time="2026-04-10T09:00:00+00:00"),
                           frame(3, time="2026-01-10T09:00:00")])))
    times = [r[0] for r in con.execute("SELECT captured_at FROM frame ORDER BY id")]
    # Lebanon is UTC+3 in April (summer time) and UTC+2 in January.
    assert times == ["2026-04-10T06:00:00Z", "2026-04-10T09:00:00Z", "2026-01-10T07:00:00Z"]


@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.stem)
def test_sample_scans(app, con, browser, path):
    b = browser("grower")
    reply = b.client.post("/api/scans", headers={"X-CSRF-Token": b.csrf()}, data={"file": (io.BytesIO(path.read_bytes()), "s.zip")})
    assert reply.status_code == 201 and reply.json["frames"] == 210
    assert con.execute("SELECT simulated FROM session").fetchone()[0] == 1


def test_missing_file_field(app):
    r = app.test_client().post("/api/scans", headers={"Authorization": f"Bearer {TOKENS['wearable-01']}"}, data={"x": "1"})
    assert r.status_code == 400
