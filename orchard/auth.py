"""Who is asking, and what may they do.

Secure by default: guard() runs before every request and refuses anything that is not listed in
PUBLIC, so a new page is protected even if its author forgets about logins.
"""
import hashlib
import hmac
import secrets
import time
from functools import wraps

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db, log, now_utc, transaction
from .i18n import t

bp = Blueprint("auth", __name__)

# Endpoints that work without a login. api.upload_scan checks a device token itself.
PUBLIC = {"static", "auth.login", "auth.set_language", "api.upload_scan"}
# What a user who still has a temporary password may open.
BEFORE_PASSWORD_CHANGE = {"static", "auth.login", "auth.logout", "auth.set_language", "admin.account"}

PERMISSIONS = {
    "upload": {"grower", "admin"},
    "delete": {"grower", "admin"},
    "edit_advice": {"agronomist", "admin"},
    "admin": {"admin"},
}
ROLES = ("grower", "agronomist", "admin")

MAX_FAILURES = 5          # per user name and address...
MAX_FAILURES_ADDRESS = 30  # ...and per address, whatever the names
FAILURE_WINDOW = 15 * 60  # seconds
MIN_PASSWORD = 10
COMMON_PASSWORDS = {"1234567890", "0123456789", "password123", "qwertyuiop", "password1234", "orchardscanner",
                    "applescab1", "1111111111", "letmein1234", "administrator"}


def hash_password(password):
    return generate_password_hash(password, method="scrypt")  # slow, salted and memory-hard


# Checked when the user name is unknown, so both cases take equally long to answer.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def password_problem(password, username):
    """Return a text key explaining what is wrong, or None."""
    if len(password) < MIN_PASSWORD:
        return "pw.short"
    if len(password) > 200:
        return "pw.long"
    if username.lower() in password.lower() or password.lower() in COMMON_PASSWORDS or len(set(password)) < 4:
        return "pw.weak"
    return None


def can(permission):
    return g.user is not None and g.user["role"] in PERMISSIONS[permission]


def needs(permission):
    def wrap(view):
        @wraps(view)
        def inner(*args, **kwargs):
            if not can(permission):
                abort(403)
            return view(*args, **kwargs)
        return inner
    return wrap


# ------------------------------------------------------------ before every request
def load_user():
    """The cookie is signed by Flask, but the account is read fresh each time, so switching
    a user off or changing the password ends their logins at once."""
    g.user = None
    if "uid" in session:
        row = get_db().execute("SELECT * FROM user WHERE id = ? AND active = 1", (session["uid"],)).fetchone()
        if row and row["login_version"] == session.get("ver"):
            g.user = row
        else:
            session.clear()


def csrf_token():
    """Another website can make the browser send our cookie, but it cannot read this value."""
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def csrf_ok():
    sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
    return "csrf" in session and hmac.compare_digest(sent.encode(), session["csrf"].encode())


def guard():
    if request.endpoint is None:
        return None  # unknown address: Flask answers 404
    if g.user is None and request.endpoint not in PUBLIC:
        if wants_json():
            return {"error": t("err.login")}, 401
        if request.method != "GET":
            return redirect(url_for("auth.login"))
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
    if g.user is not None and g.user["must_change_password"] and request.endpoint not in BEFORE_PASSWORD_CHANGE:
        return redirect(url_for("admin.account"))
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.endpoint != "api.upload_scan" and not csrf_ok():
        abort(400, "csrf")
    return None


def wants_json():
    return request.path.startswith("/api/") or request.headers.get("X-Requested-With") == "fetch"


# ------------------------------------------------------------ devices
def device_from_token():
    """The device behind 'Authorization: Bearer <token>', or None.

    Tokens are 256 random bits, so a plain SHA-256 is enough; slow hashing is for guessable passwords.
    """
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    return get_db().execute(
        "SELECT d.*, u.username AS owner FROM device d JOIN user u ON u.id = d.owner_id "
        "WHERE d.token_hash = ? AND d.active = 1 AND u.active = 1", (hash_token(token.strip()),)).fetchone()


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_device_token():
    return "orchard_" + secrets.token_urlsafe(32)


# ------------------------------------------------------------ users
def create_user(db, username, display_name, password, role, lang="en", must_change=True):
    return db.execute(
        "INSERT INTO user (username, display_name, password_hash, role, lang, must_change_password, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (username, display_name, hash_password(password), role, lang, int(must_change), now_utc())).lastrowid


def set_password(db, user_id, password, must_change):
    db.execute("UPDATE user SET password_hash = ?, must_change_password = ?, login_version = login_version + 1 "
               "WHERE id = ?", (hash_password(password), int(must_change), user_id))


# ------------------------------------------------------------ pages
def safe_next(target):
    """Only follow ?next= to our own pages, never to another website."""
    if target and target.startswith("/") and not target.startswith(("//", "/\\")) \
            and not any(c in target for c in "\r\n\t\\"):
        return target
    return url_for("pages.map_page")


def _too_many_failures(db, username, address):
    db.execute("DELETE FROM login_failure WHERE at < ?", (time.time() - FAILURE_WINDOW,))
    same_name, total = db.execute(
        "SELECT COALESCE(SUM(username = ?), 0), COUNT(*) FROM login_failure WHERE address = ?",
        (username, address)).fetchone()
    return same_name >= MAX_FAILURES or total >= MAX_FAILURES_ADDRESS


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(safe_next(request.args.get("next")))
    if request.method == "GET":
        return render_template("login.html")

    db = get_db()
    username = request.form.get("username", "").strip()[:64]
    password = request.form.get("password", "")[:200]
    address = request.remote_addr or "?"
    if _too_many_failures(db, username, address):
        return render_template("login.html", error=t("login.wait"), username=username), 429

    user = db.execute("SELECT * FROM user WHERE username = ?", (username,)).fetchone()
    right = check_password_hash(user["password_hash"] if user else _DUMMY_HASH, password)
    if not (user and right and user["active"]):
        db.execute("INSERT INTO login_failure VALUES (?, ?, ?)", (username, address, time.time()))
        # Only log names that exist: people sometimes type their password into the name field.
        log("login_failed", who=user["username"] if user else "?")
        return render_template("login.html", error=t("login.wrong"), username=username), 401

    db.execute("DELETE FROM login_failure WHERE username = ? AND address = ?", (username, address))
    lang = session.get("lang") if session.get("lang_picked") else None
    session.clear()  # a fresh session, so a cookie planted before login is worthless
    session.permanent = True
    session["uid"], session["ver"] = user["id"], user["login_version"]
    if lang and lang != user["lang"]:  # they chose a language on the login page: remember it
        db.execute("UPDATE user SET lang = ? WHERE id = ?", (lang, user["id"]))
    log("login", who=user["username"])
    return redirect(safe_next(request.args.get("next")))


@bp.post("/logout")
def logout():
    lang = g.user["lang"]
    session.clear()
    session["lang"] = lang  # the login page stays in the language they were reading
    return redirect(url_for("auth.login"))


@bp.post("/language")
def set_language():
    lang = request.form.get("lang")
    if lang not in ("en", "ar"):
        abort(400)
    session["lang_picked"] = g.user is None  # picked on the login page: becomes the account's language
    if g.user:
        get_db().execute("UPDATE user SET lang = ? WHERE id = ?", (lang, g.user["id"]))
    session["lang"] = lang
    return redirect(safe_next(request.form.get("next")))


def change_own_password():
    """Handles the password form on the account page. Returns an error text, or None if it worked."""
    db = get_db()
    current, new = request.form.get("current", ""), request.form.get("new", "")
    if not check_password_hash(g.user["password_hash"], current[:200]):
        return t("pw.current_wrong")
    if new != request.form.get("again", ""):
        return t("pw.differ")
    if new == current:
        return t("pw.same")
    problem = password_problem(new, g.user["username"])
    if problem:
        return t(problem)
    with transaction(db):
        set_password(db, g.user["id"], new, must_change=False)
        log("password_changed")
    session["ver"] = g.user["login_version"] + 1  # keep this login, end all others
    flash(t("pw.changed"), "ok")
    return None
