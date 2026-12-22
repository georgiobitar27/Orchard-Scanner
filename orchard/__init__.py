"""Orchard Scanner dashboard: application factory, security headers and error pages."""
import logging
import os
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, g, render_template, request, session, url_for
from werkzeug.exceptions import HTTPException

from . import auth, db, i18n, rules

ROOT = Path(__file__).resolve().parent.parent

# Addresses the browser may load map pictures from. Everything else must come from this server.
TILE_HOSTS = "https://server.arcgisonline.com https://tile.openstreetmap.org https://api.maptiler.com"
CSP = ("default-src 'self'; "
       f"img-src 'self' data: {TILE_HOSTS}; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def secret_key(data_dir):
    """Signs the login cookies. Made once per installation, never in the code or in git."""
    path = data_dir / "secret_key"
    if not path.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="ascii")
    return path.read_text(encoding="ascii").strip()


def create_app(data_dir=None, **config):
    data_dir = Path(data_dir or os.environ.get("ORCHARD_DATA") or ROOT / "instance")
    app = Flask(__name__, instance_path=str(data_dir.resolve()))
    app.config.update(
        DATA_DIR=data_dir, DATABASE=str(data_dir / "orchard.db"), UPLOADS=data_dir / "uploads",
        MAP_KEYS=ROOT / "map_keys.json",
        TIMEZONE="Asia/Beirut",
        MAX_CONTENT_LENGTH=1024 * 1024,  # 1 MB for forms; the upload route raises it for itself
        SESSION_COOKIE_NAME="orchard_login", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=False,     # manage.py turns this on together with TLS
        PERMANENT_SESSION_LIFETIME=timedelta(days=14),
    )
    app.config.update(config)
    app.secret_key = app.config.get("SECRET_KEY") or secret_key(data_dir)
    db.init_db(app.config["DATABASE"])

    from . import admin, api, export, pages
    for module in (auth, pages, api, admin, export):
        app.register_blueprint(module.bp)

    app.teardown_appcontext(db.close_db)
    app.before_request(auth.load_user)
    app.before_request(auth.guard)
    app.after_request(security_headers)
    app.register_error_handler(HTTPException, http_error)
    app.register_error_handler(Exception, server_error)
    app.context_processor(template_values)
    app.jinja_env.globals.update(t=i18n.t, tn=i18n.tn, day=i18n.day, clock=i18n.clock, when=i18n.when,
                                 picker=i18n.picker, pct=i18n.pct, limit=i18n.limit,
                                 can=auth.can, csrf_token=auth.csrf_token, static=static, why_key=why_key,
                                 result_key=result_key)
    logging.getLogger("PIL").setLevel(logging.WARNING)
    return app


def static(filename):
    """Address of a static file that changes when the file does, so browsers can cache it for long."""
    path = Path(__file__).parent / "static" / filename
    return url_for("static", filename=filename, v=int(path.stat().st_mtime))


def result_key(d):
    """The headline of one result."""
    if d["class"] == "healthy" and d["feedback"] == "confirmed":
        return "result.missed"
    if d["pin"]:
        return "result." + d["pin"]
    # A confidently healthy photo never had a pin, so there was nothing to reject.
    return "result.rejected" if d["feedback"] == "rejected" and d["class"] != "healthy" else "result.none"


def why_key(d, threshold):
    """Which sentence explains the colour of this result."""
    if d["class"] == "healthy" and d["confidence"] >= threshold and d["feedback"] == "confirmed":
        return "why.missed"
    if d["feedback"] == "rejected":
        return "why.rejected"
    if d["pin"] == rules.RED:
        return "why.red"
    if d["pin"] == rules.ORANGE:
        return "why.other" if d["class"] == "other_disease" and d["confidence"] >= threshold else "why.low"
    return "why.healthy"


def template_values():
    from . import queries
    user = g.get("user")
    nav = [("pages.map_page", "map", ()), ("pages.review", "review", ()), ("pages.photos", "photos", ("pages.detection",)),
           ("pages.history", "history", ()), ("pages.advice", "advice", ("pages.edit_advice",))]
    if auth.can("upload") if user else False:
        nav.append(("pages.upload", "upload", ()))
    nav.append(("admin.account", "settings", tuple(
        f"admin.{x}" for x in ("detection_settings", "users", "edit_user", "devices", "orchards", "activity"))))
    ready = user and not user["must_change_password"]
    return {"user": user, "lang": i18n.current_lang(), "nav": nav, "todo": queries.count("todo") if ready else 0}


def security_headers(response):
    h = response.headers
    h.setdefault("Content-Security-Policy", CSP)
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    # Map servers need to see which site is asking (MapTiler checks it), but never the full address.
    h["Referrer-Policy"] = "strict-origin-when-cross-origin"
    h["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
    if request.endpoint == "static":
        h["Cache-Control"] = "public, max-age=31536000, immutable" if "v" in request.args else "public, max-age=86400"
    elif "Cache-Control" not in h:
        h["Cache-Control"] = "no-store"  # private pages must not stay in the cache after logging out
    return response


def http_error(e):
    code = e.code or 500
    if code < 400:
        return e
    known = code if code in (400, 403, 404, 413) else 400 if code < 500 else 500
    title, text = i18n.t(f"err.{known}"), i18n.t(f"err.{known}_long")
    if auth.wants_json():
        return {"error": title}, code
    return render_template("error.html", title=title, text=text), code


def server_error(e):
    from flask import current_app
    current_app.logger.exception("Error while answering %s %s", request.method, request.path)
    if auth.wants_json():
        return {"error": i18n.t("err.500")}, 500
    try:
        return render_template("error.html", title=i18n.t("err.500"), text=i18n.t("err.500_long")), 500
    except Exception:  # the error page itself needs the database, which may be the problem
        return "Internal server error", 500
