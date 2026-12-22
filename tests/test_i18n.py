"""NFR-12: both languages are complete."""
import re
from pathlib import Path

import pytest
from conftest import frame, manifest, package

from orchard import i18n

CODE = Path(i18n.__file__).parent


def test_both_languages_are_complete():
    for key, (en, ar) in i18n.TEXT.items():
        assert en.strip() and ar.strip(), key
        assert set(re.findall(r"{(\w+)}", en)) == set(re.findall(r"{(\w+)}", ar)), key
    for key, (en, ar) in i18n.PLURAL.items():
        assert (len(en), len(ar)) == (3, 6), key


def test_every_key_in_the_code_exists():
    source = "".join(p.read_text(encoding="utf-8") for p in [*CODE.glob("*.py"), *(CODE / "templates").glob("*.html")]
                     if p.name != "i18n.py")
    script = "".join(p.read_text(encoding="utf-8") for p in (CODE / "static/js").glob("*.js"))
    used = set(re.findall(r"\bt\(['\"]([a-z_.]+[a-z_])['\"]", source)) | set(re.findall(r'text\["([a-z_.]+[a-z_])"\]', script))
    assert len(used) > 120
    assert used <= set(i18n.TEXT) | set(i18n.PLURAL), used - set(i18n.TEXT)
    actions = set(re.findall(r'\blog\("(\w+)"', source))
    assert {f"act.{a}" for a in actions} <= set(i18n.TEXT)


@pytest.mark.parametrize("n, form", [(0, 0), (1, 1), (2, 2), (3, 3), (10, 3), (11, 4), (99, 4), (100, 5), (102, 5), (103, 3), (111, 4)])
def test_arabic_plurals(n, form):
    assert i18n.plural_form("ar", n) == form


def test_confidence_is_never_certain():
    assert [i18n.pct(x) for x in (1, 0.9996, 0.8999, 0.9, 0.57, 0)] == ["99.9%", "99.9%", "89.9%", "90.0%", "57.0%", "0.0%"]


@pytest.mark.parametrize("name", ["admin", "grower"])
def test_every_page_opens_in_both_languages(app, browser, send, con, name):
    send(package(manifest([frame(1), frame(2, "healthy", 0.6), frame(3, "healthy", 0.99), frame(4, "other_disease", lat=None, lon=None)])))
    send(package(manifest([frame(1), frame(2)], session_id="scan-2")))
    con.execute("INSERT INTO orchard_access SELECT id, 1 FROM user WHERE username = 'admin'")
    b = browser(name)
    pages = ["/", "/review", "/photos", "/photos?show=all", "/history", "/advice", "/upload", "/detections/1", "/detections/3",
             "/settings/", "/settings/detection", "/nowhere"]
    if name == "admin":
        pages += ["/advice/scab/edit", "/settings/users", "/settings/users/1", "/settings/devices", "/settings/orchards", "/settings/activity"]
    for lang, direction in (("ar", "rtl"), ("en", "ltr")):
        b.post("/language", {"lang": lang, "next": "/"})
        for url in pages:
            reply = b.get(url)
            assert reply.status_code == (404 if url == "/nowhere" else 200), url
            assert f'lang="{lang}" dir="{direction}"' in reply.text, url


def test_language_is_chosen_from_the_browser_and_kept_after_login(app):
    from conftest import Browser
    b = Browser(app)
    assert 'dir="rtl"' in b.get("/login", headers={"Accept-Language": "ar-LB,ar;q=0.9"}).text
    b.post("/language", {"lang": "ar", "next": "/login"})
    b.login("grower")
    assert 'dir="rtl"' in b.get("/advice").text
    b.post("/logout")
    assert 'dir="rtl"' in b.get("/login").text
    b.login("expert")  # someone else on the same phone keeps their own language
    assert 'dir="ltr"' in b.get("/advice").text
