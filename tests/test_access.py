"""FR-18, NFR-13, NFR-14: who may do what."""
import io
import re

import pytest
from conftest import PASSWORD, TOKENS, Browser, frame, jpeg, manifest, package

from orchard import auth

PUBLIC = {"static", "auth.login", "auth.set_language", "api.upload_scan"}


def urls(app, method):
    """Every address of the application, with numbers filled in."""
    for rule in app.url_map.iter_rules():
        if method in rule.methods and rule.endpoint not in PUBLIC:
            yield re.sub(r"<[^>]*name>", "scab", re.sub(r"<int:[^>]+>", "1", rule.rule))


def test_every_page_needs_a_login(app, send):
    send()
    client, seen = app.test_client(), 0
    for url in urls(app, "GET"):
        seen += 1
        reply = client.get(url)
        assert reply.status_code in (302, 401), url
        assert reply.status_code == 401 or reply.location.startswith("/login"), url
    assert seen > 20


def test_every_change_needs_a_csrf_token(app, browser, send, con):
    send()
    b = browser("admin")
    b.csrf()
    seen = 0
    for url in urls(app, "POST"):
        seen += 1
        for data in ({}, {"csrf": "wrong"}, {"csrf": "é"}):
            assert b.client.post(url, data=data).status_code == 400, url
    assert seen > 8
    assert con.execute("SELECT COUNT(*) FROM session").fetchone()[0] == 1
    assert app.test_client().post("/login", data={"username": "admin", "password": PASSWORD}).status_code == 400


# ------------------------------------------------------------ orchards
SCAN_URLS = ["/api/scans/1/map", "/photos/1", "/photos/1/small", "/detections/1", "/?orchard=1", "/photos?orchard=1",
             "/history?orchard=1", "/export/scan/1.csv", "/export/labels.csv?orchard=1", "/export/labels.zip?orchard=1"]


@pytest.mark.parametrize("name, status", [("grower", 200), ("admin", 200), ("other", 404), ("expert", 404)])
def test_people_see_only_their_orchards(browser, send, name, status):
    send()
    b = browser(name)
    assert {u: b.get(u).status_code for u in SCAN_URLS} == {u: status for u in SCAN_URLS}


def test_other_grower_cannot_change_anything(browser, send, con):
    send()
    b = browser("other")
    for url, data in (("/detections/1/answer", {"label": "healthy"}), ("/photos/1/delete", {}), ("/scans/1/delete", {})):
        assert b.post(url, data).status_code == 404, url
    assert tuple(con.execute("SELECT feedback, image_path FROM detection d JOIN frame f ON f.id = d.frame_id").fetchone()) \
        == (None, "1/000001.jpg")
    assert "North" not in b.get("/").text and "North" not in b.get("/photos").text
    assert b.get("/settings/detection/preview?percent=90").json == {"red": 0, "orange": 0}


def test_admin_gives_an_agronomist_access(browser, send, con):
    send()
    expert = browser("expert")
    assert expert.get("/detections/1").status_code == 404
    uid = con.execute("SELECT id FROM user WHERE username = 'expert'").fetchone()[0]
    browser("admin").post(f"/settings/users/{uid}", {"do": "save", "display_name": "Expert", "role": "agronomist", "active": "1", "orchard": "1"})
    assert expert.get("/detections/1").status_code == 200


# ------------------------------------------------------------ roles
@pytest.mark.parametrize("url", ["/settings/users", "/settings/users/1", "/settings/devices", "/settings/orchards",
                                 "/settings/activity", "/export/activity.csv"])
@pytest.mark.parametrize("name", ["grower", "expert"])
def test_management_is_for_admins(browser, url, name):
    assert browser(name).get(url).status_code == 403
    assert browser("admin").get(url).status_code == 200


def test_threshold_is_changed_by_admins_only(browser, con):
    assert browser("grower").post("/settings/detection", {"threshold": 50, "max_upload_mb": 100}).status_code == 403
    admin = browser("admin")
    for bad in ("49", "100", "", "abc"):
        assert admin.post("/settings/detection", {"threshold": bad, "max_upload_mb": 100}).status_code == 400
    assert con.execute("SELECT value FROM setting WHERE key = 'threshold'").fetchone()[0] == "0.9"


def test_only_experts_edit_advice(browser):
    text = {"advice_en": "Test text", "advice_ar": "نص تجريبي", "source": "Test"}
    assert browser("grower").post("/advice/scab/edit", text).status_code == 403
    expert = browser("expert")
    assert "Placeholder" in expert.get("/advice").text
    assert expert.post("/advice/scab/edit", text | {"source": ""}).status_code == 400
    assert expert.post("/advice/scab/edit", text).status_code == 302
    assert "Test text" in expert.get("/advice").text
    assert expert.post("/advice/nothing/edit", text).status_code == 404


def test_agronomist_cannot_upload_or_delete(browser, send, con):
    send()
    con.execute("INSERT INTO orchard_access SELECT id, 1 FROM user WHERE username = 'expert'")
    b = browser("expert")
    assert b.get("/upload").status_code == 403
    r = b.client.post("/api/scans", headers={"X-CSRF-Token": b.csrf()}, data={"file": (io.BytesIO(package()), "s.zip")})
    assert r.status_code == 403
    assert b.post("/scans/1/delete").status_code == b.post("/photos/1/delete").status_code == 403


# ------------------------------------------------------------ devices
def test_device_tokens(app, send, con):
    assert app.test_client().post("/api/scans", data={"file": (io.BytesIO(package()), "s.zip")}).status_code == 401
    assert send(token="wrong").status_code == 401
    assert send(device="wearable-02").status_code == 403  # right token, but scan.json names another device
    con.execute("UPDATE device SET active = 0 WHERE device_id = 'wearable-01'")
    assert send().status_code == 401
    con.execute("UPDATE device SET active = 1")
    con.execute("UPDATE user SET active = 0 WHERE username = 'grower'")
    assert send().status_code == 401  # switching a person off also stops their devices
    assert con.execute("SELECT COUNT(*) FROM session").fetchone()[0] == 0


def test_stolen_token_cannot_write_into_another_orchard(send, con):
    send()
    reply = send(package(manifest(session_id="scan-2", device_id="wearable-02")), device="wearable-02")
    assert reply.status_code == 403
    assert con.execute("SELECT COUNT(*) FROM session").fetchone()[0] == 1


def test_token_is_only_good_for_uploading(app, send):
    send()
    for url in SCAN_URLS:
        assert app.test_client().get(url, headers={"Authorization": f"Bearer {TOKENS['wearable-01']}"}).status_code in (302, 401)


def test_device_life_cycle(browser, send, con):
    admin = browser("admin")
    owner = con.execute("SELECT id FROM user WHERE username = 'grower'").fetchone()[0]
    page = admin.post("/settings/devices", {"do": "add", "device_id": "pi-9", "owner": owner}).text
    token = re.search(r"orchard_[\w-]{43}", page)[0]
    assert token not in admin.get("/settings/devices").text  # shown once
    assert token not in str([tuple(r) for r in con.execute("SELECT * FROM device")])  # stored as a hash only
    data = package(manifest(device_id="pi-9"))
    assert send(data, token=token).status_code == 201
    row = con.execute("SELECT id FROM device WHERE device_id = 'pi-9'").fetchone()[0]
    admin.post("/settings/devices", {"do": "revoke", "id": row})
    assert send(data, token=token).status_code == 401
    assert admin.post("/settings/devices", {"do": "add", "device_id": "../x", "owner": owner}).status_code == 400


# ------------------------------------------------------------ photos and answers
def test_deleting_a_photo_removes_the_files(browser, send, app):
    send()
    b = browser("grower")
    assert b.get("/photos/1/small").status_code == 200
    folder = app.config["UPLOADS"] / "1"
    assert len(list(folder.iterdir())) == 2
    assert b.post("/photos/1/delete").status_code == 302
    assert list(folder.iterdir()) == []
    assert b.get("/photos/1").status_code == b.get("/photos/1/small").status_code == 404
    assert "This photo was deleted" in b.get("/detections/1").text


def test_answers(browser, send, con):
    send(package(manifest([frame(1, "healthy", 0.7), frame(2)])))
    b = browser("grower")
    assert "2 photos" not in b.get("/review").text and "1 photo to review" in b.get("/review").text
    assert b.post("/detections/1/answer", {"label": "scab"}).status_code == 302
    assert b.get("/api/scans/1/map").json["orange"] == 1  # confirmed: still orange by the rule
    assert "Nothing left to review" in b.get("/review").text  # but out of the queue
    b.post("/detections/1/answer", {"label": "healthy"})
    assert b.get("/api/scans/1/map").json["orange"] == 0  # rejected: no pin
    b.post("/detections/1/answer", {"label": ""})
    assert b.get("/api/scans/1/map").json["orange"] == 1  # undone
    assert b.post("/detections/1/answer", {"label": "mites"}).status_code == 400
    assert [r[0] for r in con.execute("SELECT label FROM review_log ORDER BY id")] == ["scab", "healthy", None]


def test_problem_the_model_missed_gets_a_pin(browser, send):
    send(package(manifest([frame(1, "healthy", 0.99)])))
    b = browser("grower")
    assert b.get("/api/scans/1/map").json["places"] == []
    b.post("/detections/1/answer", {"label": "scab"})
    data = b.get("/api/scans/1/map").json
    assert (data["red"], data["orange"], len(data["pins"])) == (0, 1, 1)
    assert "A person saw a problem here" in b.get("/detections/1").text
    assert "Nothing left to review" in b.get("/review").text  # it already has its answer
    b.post("/detections/1/answer", {"label": ""})
    assert b.get("/api/scans/1/map").json["places"] == []


def test_every_result_shows_confidence_and_disclaimer(browser, send):
    """FR-12, NFR-17."""
    send(package(manifest([frame(1, "scab", 1.0), frame(2, "healthy", 0.99)])))
    b = browser("grower")
    for n in (1, 2):
        page = b.get(f"/detections/{n}").text
        assert "not a diagnosis" in page and "%" in page
    visible = re.sub(r"<[^>]*>", " ", b.get("/detections/1").text)  # without the meter's drawing sizes
    assert "99.9%" in visible and "100" not in visible


# ------------------------------------------------------------ hostile text and headers
def test_text_from_a_scan_is_escaped(browser, send):
    evil = '<script>alert(1)</script>"\'<img src=x>'
    send(package(manifest(orchard_name=evil, model=evil)))
    b = browser("grower")
    for url in ("/", "/photos", "/history", "/detections/1", "/detections/1?partial=1"):
        assert "<script>alert" not in b.get(url).text and "<img src=x>" not in b.get(url).text, url


def test_formulas_are_defused_in_csv(browser, send):
    send(package(manifest(model='=HYPERLINK("http://evil.example")')))
    assert "'=HYPERLINK" in browser("grower").get("/export/scan/1.csv").text


def test_security_headers(browser, send):
    send()
    b = browser("grower")
    page = b.get("/")
    assert "unsafe" not in page.headers["Content-Security-Policy"]
    assert page.headers["Cache-Control"] == "no-store"
    assert " style=" not in page.text and "<script>" not in page.text  # the policy would block them
    photo = b.get("/photos/1")
    assert photo.mimetype == "image/jpeg" and photo.headers["X-Content-Type-Options"] == "nosniff"
    assert photo.data == jpeg()
    cookie = b.client.get_cookie("orchard_login")
    assert cookie.http_only and cookie.same_site == "Lax"


def test_labels_zip_has_a_folder_per_label(browser, send):
    import zipfile
    send(package(manifest([frame(1), frame(2), frame(3)])))
    b = browser("grower")
    b.post("/detections/1/answer", {"label": "scab"})
    b.post("/detections/2/answer", {"label": "healthy"})
    names = zipfile.ZipFile(io.BytesIO(b.get("/export/labels.zip").data)).namelist()
    assert sorted(names) == ["healthy/scan-1_f00002.jpg", "labels.csv", "scab/scan-1_f00001.jpg"]


def test_guard_and_test_agree_on_public_pages():
    assert auth.PUBLIC == PUBLIC
