"""FR-18, NFR-13: logins and passwords."""
import re
import time

import pytest
from conftest import PASSWORD, REAL_HASH, Browser


def test_no_default_accounts(tmp_path):
    from orchard import create_app, db
    app = create_app(tmp_path / "empty")
    assert db.connect(app.config["DATABASE"]).execute("SELECT COUNT(*) FROM user").fetchone()[0] == 0


def test_passwords_are_hashed(con):
    hashes = [r[0] for r in con.execute("SELECT password_hash FROM user")]
    assert all(h.startswith("scrypt:") and PASSWORD not in h for h in hashes) and len(set(hashes)) == len(hashes)
    assert REAL_HASH(PASSWORD).startswith("scrypt:32768:8:1$")  # full strength outside the tests


def test_wrong_logins_look_the_same_and_are_limited(browser, app, con):
    b = Browser(app)
    wrong, unknown = b.login("grower", "x" * 12), b.login("nobody", "x" * 12)
    assert wrong.status_code == unknown.status_code == 401
    strip = lambda r: re.sub(r'value="[^"]*"|content="[^"]*"', "", r.text)  # noqa: E731
    assert strip(wrong) == strip(unknown)
    for _ in range(4):
        assert b.login("grower", "x" * 12).status_code == 401
    assert b.login("grower").status_code == 429  # even the right password has to wait now
    assert b.login("admin").status_code == 302   # other accounts are not locked
    con.execute("UPDATE login_failure SET at = ?", (time.time() - 16 * 60,))
    assert Browser(app).login("grower").status_code == 302


@pytest.mark.parametrize("target, goes_to", [("/history", "/history"), ("//evil.example", "/"), ("https://evil.example", "/"),
                                             ("/\\evil.example", "/"), ("/x\r\nSet-Cookie:a=b", "/"), ("", "/")])
def test_login_never_redirects_to_another_site(app, target, goes_to):
    b = Browser(app)
    r = b.client.post("/login", query_string={"next": target}, data={"csrf": b.csrf(), "username": "grower", "password": PASSWORD})
    assert r.location == goes_to


def test_new_user_must_choose_a_password(browser, app):
    page = browser("admin").post("/settings/users", {"display_name": "New", "username": "newbie", "role": "grower"}).text
    temporary = re.search(r"<code[^>]*>([^<]+)</code>", page)[1]
    b = Browser(app)
    assert b.login("newbie", temporary).status_code == 302
    assert b.get("/history").location == "/settings/"
    form = {"current": temporary, "new": "short", "again": "short"}
    assert b.post("/settings/", form).status_code == 400
    assert b.post("/settings/", form | {"new": "newbie12345", "again": "newbie12345"}).status_code == 400
    assert b.post("/settings/", form | {"new": "pear-stone-77", "again": "pear-stone-77"}).status_code == 302
    assert b.get("/history").status_code == 200


def test_changing_or_resetting_a_password_ends_other_logins(browser, con):
    first, second = browser("grower"), browser("grower")
    first.post("/settings/", {"current": PASSWORD, "new": "pear-stone-77", "again": "pear-stone-77"})
    assert first.get("/history").status_code == 200
    assert second.get("/history").status_code == 302
    uid = con.execute("SELECT id FROM user WHERE username = 'grower'").fetchone()[0]
    browser("admin").post(f"/settings/users/{uid}", {"do": "reset"})
    assert first.get("/history").status_code == 302


def test_switching_a_user_off_works_at_once(browser, con):
    b = browser("grower")
    uid = con.execute("SELECT id FROM user WHERE username = 'grower'").fetchone()[0]
    browser("admin").post(f"/settings/users/{uid}", {"do": "save", "display_name": "G", "role": "grower"})
    assert b.get("/history").status_code == 302
    assert b.login("grower").status_code == 401


def test_admin_cannot_lock_themselves_out(browser, con):
    uid = con.execute("SELECT id FROM user WHERE username = 'admin'").fetchone()[0]
    admin = browser("admin")
    admin.post(f"/settings/users/{uid}", {"do": "save", "display_name": "A", "role": "grower"})
    assert tuple(con.execute("SELECT role, active FROM user WHERE id = ?", (uid,)).fetchone()) == ("admin", 1)


def test_forged_cookie(app):
    c = app.test_client()
    c.set_cookie("orchard_login", "eyJ1aWQiOjEsInZlciI6MX0.aaaaaa.bbbbbbbbbbbbbbbbbbbbbbbbbbb")
    assert c.get("/history").status_code == 302
