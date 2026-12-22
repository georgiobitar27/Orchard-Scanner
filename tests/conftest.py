"""A fresh dashboard per test, in a temporary folder. Nothing here touches the real instance/."""
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.security import generate_password_hash

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from orchard import auth, create_app, db  # noqa: E402

PASSWORD = "walnut-river-42"  # test accounts only
TOKENS = {"wearable-01": "test-token-one", "wearable-02": "test-token-two"}


# The same algorithm with a low cost, for test accounts only: logging in hundreds of times at
# full strength would take most of the run. test_accounts.py checks the real strength.
REAL_HASH = auth.hash_password
auth.hash_password = lambda p: generate_password_hash(p, method="scrypt:1024:8:1")
auth._DUMMY_HASH = auth.hash_password("nobody")


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    """Password hashing is slow on purpose, so the accounts are made once and copied for each test."""
    folder = tmp_path_factory.mktemp("template")
    app = create_app(folder)
    con = db.connect(app.config["DATABASE"])
    ids = {}
    for name, role in (("admin", "admin"), ("grower", "grower"), ("other", "grower"), ("expert", "agronomist")):
        ids[name] = auth.create_user(con, name, name.title(), PASSWORD, role, must_change=False)
    for device, owner in (("wearable-01", "grower"), ("wearable-02", "other")):
        con.execute("INSERT INTO device (device_id, owner_id, token_hash, created_at) VALUES (?, ?, ?, ?)",
                    (device, ids[owner], auth.hash_token(TOKENS[device]), db.now_utc()))
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    return folder


@pytest.fixture
def app(template, tmp_path):
    shutil.copytree(template, tmp_path / "data")
    return create_app(tmp_path / "data", MAP_KEYS=tmp_path / "none.json")


@pytest.fixture
def con(app):
    c = db.connect(app.config["DATABASE"])
    yield c
    c.close()


class Browser:
    """A test client that keeps cookies and fills in the CSRF token, as a browser does."""

    def __init__(self, app):
        self.client = app.test_client()

    def get(self, url, **kw):
        return self.client.get(url, **kw)

    def csrf(self):
        page = self.client.get("/settings/", follow_redirects=True).get_data(as_text=True)
        return re.search(r'name="csrf" content="([^"]+)"', page)[1]

    def post(self, url, data=None, **kw):
        return self.client.post(url, data={"csrf": self.csrf(), **(data or {})}, **kw)

    def login(self, name, password=PASSWORD):
        return self.post("/login", {"username": name, "password": password})


@pytest.fixture
def browser(app):
    def make(name=None):
        b = Browser(app)
        if name:
            assert b.login(name).status_code == 302
        return b
    return make


def jpeg(colour=(60, 120, 50), size=(64, 48), kind="JPEG"):
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, kind)
    return out.getvalue()


def frame(n=1, cls="scab", confidence=0.97, **changes):
    f = {"frame_id": f"f{n:05d}", "camera": "chest_left", "time": f"2026-04-10T09:{n // 60:02d}:{n % 60:02d}",
         "lat": 34.0 + n * 0.0001, "lon": 35.0, "image": f"images/f{n:05d}.jpg", "blurred": False,
         "prediction": {"class": cls, "confidence": confidence}}
    return f | changes


def manifest(frames=None, **session):
    return {"format_version": 1,
            "session": {"session_id": "scan-1", "orchard_id": "orchard-01", "orchard_name": "North", "device_id": "wearable-01",
                        "started_at": "2026-04-10T09:00:00", "ended_at": "2026-04-10T10:00:00", "model": "m.pt",
                        "threshold": 0.9} | session,
            "frames": [frame()] if frames is None else frames}


def package(scan=None, files=None, raw=None):
    """Build a scan zip. By default every named image is a small real JPEG."""
    scan = manifest() if scan is None else scan
    if files is None:
        files = {f["image"]: jpeg() for f in scan["frames"] if isinstance(f, dict) and isinstance(f.get("image"), str)}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("scan.json", json.dumps(scan) if raw is None else raw)
        for name, data in files.items():
            zf.writestr(name, data)
    return out.getvalue()


@pytest.fixture
def send(app):
    """Upload the way the wearable does."""
    def upload(data=None, device="wearable-01", token=None):
        headers = {"Authorization": f"Bearer {token or TOKENS[device]}"}
        return app.test_client().post("/api/scans", headers=headers, data={
            "file": (io.BytesIO(package() if data is None else data), "scan.zip")})
    return upload
