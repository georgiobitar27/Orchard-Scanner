"""Settings: own account, threshold, users, devices, orchards, activity log."""
import re
import secrets
import sqlite3

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import auth, queries, rules, scan_import
from .db import get_db, get_setting, get_threshold, log, now_utc, set_setting, transaction
from .i18n import t

bp = Blueprint("admin", __name__, url_prefix="/settings")
USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,31}")


@bp.route("/", methods=["GET", "POST"])
def account():
    error = None
    if request.method == "POST":
        error = auth.change_own_password()
        if error is None:
            return redirect(url_for("pages.map_page"))
    return render_template("settings_account.html", error=error), 400 if error else 200


# ------------------------------------------------------------ threshold and upload size (FR-06)
@bp.route("/detection", methods=["GET", "POST"])
def detection_settings():
    error = None
    if request.method == "POST":
        if not auth.can("admin"):
            abort(403)
        percent = request.form.get("threshold", type=int)
        size = request.form.get("max_upload_mb", type=int)
        if percent is None or not rules.MIN_THRESHOLD <= percent / 100 <= rules.MAX_THRESHOLD \
                or size is None or not 10 <= size <= 8000:
            error = t("thr.bad")
        else:
            before = f"{get_threshold():.2f}"
            with transaction(get_db()):
                set_setting("threshold", percent / 100)
                set_setting("max_upload_mb", size)
                log("settings_changed", f"threshold {before} -> {percent / 100:.2f}, upload {size} MB")
            flash(t("form.saved"), "ok")
            return redirect(url_for("admin.detection_settings"))
    threshold = get_threshold()
    return render_template("settings_detection.html", threshold=threshold, preview=_pins_at(threshold), error=error,
                           max_upload_mb=get_setting("max_upload_mb"), zone=current_app.config["TIMEZONE"]), 400 if error else 200


@bp.get("/detection/preview")
def threshold_preview():
    percent = request.args.get("percent", type=int)
    if percent is None or not 50 <= percent <= 99:
        abort(400)
    return _pins_at(percent / 100)


def _pins_at(threshold):
    """How many pins there would be with another threshold, before saving it."""
    role, user_id = g.user["role"], g.user["id"]
    row = get_db().execute(
        "SELECT COALESCE(SUM(pin = 'red'), 0) AS red, COALESCE(SUM(pin = 'orange'), 0) AS orange FROM ("
        "SELECT pin_for(d.class, d.confidence, ?, d.feedback) AS pin FROM detection d JOIN frame f ON f.id = d.frame_id "
        "JOIN session s ON s.id = f.session_id WHERE ? = 'admin' OR s.orchard_id IN "
        "(SELECT orchard_id FROM orchard_access WHERE user_id = ?))", (threshold, role, user_id)).fetchone()
    return dict(row)


# ------------------------------------------------------------ users
def _temporary_password():
    # 12 characters without look-alikes (0/O, 1/l/I): about 69 bits, easy to read out loud.
    letters = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(3))


def _set_access(db, user_id):
    db.execute("DELETE FROM orchard_access WHERE user_id = ?", (user_id,))
    for orchard in set(request.form.getlist("orchard", type=int)):
        db.execute("INSERT INTO orchard_access SELECT ?, id FROM orchard WHERE id = ?", (user_id, orchard))


def _users_page(error=None, fresh=None, form=None):
    users = get_db().execute(
        "SELECT u.*, (SELECT GROUP_CONCAT(o.name, ', ') FROM orchard_access a JOIN orchard o ON o.id = a.orchard_id "
        "WHERE a.user_id = u.id) AS orchards FROM user u ORDER BY u.active DESC, u.display_name").fetchall()
    return render_template("settings_users.html", users=users, orchards=queries.orchards(), roles=auth.ROLES,
                           error=error, fresh=fresh, form=form or {}), 400 if error else 200


@bp.route("/users", methods=["GET", "POST"])
@auth.needs("admin")
def users():
    if request.method == "GET":
        return _users_page()
    form = {k: request.form.get(k, "").strip() for k in ("display_name", "username", "role")}
    if not form["display_name"] or len(form["display_name"]) > 80 or not USERNAME.fullmatch(form["username"]) \
            or form["role"] not in auth.ROLES:
        return _users_page(t("users.bad"), form=form)
    password, db = _temporary_password(), get_db()
    try:
        with transaction(db):
            user_id = auth.create_user(db, form["username"], form["display_name"], password, form["role"])
            _set_access(db, user_id)
            log("user_created", f"{form['username']} ({form['role']})")
    except sqlite3.IntegrityError:
        return _users_page(t("users.taken"), form=form)
    # Shown in this one answer only. It is never stored, logged or put in an address.
    return _users_page(fresh={"who": form["username"], "password": password})


@bp.route("/users/<int:user_id>", methods=["GET", "POST"])
@auth.needs("admin")
def edit_user(user_id):
    db = get_db()
    u = db.execute("SELECT * FROM user WHERE id = ?", (user_id,)).fetchone() or abort(404)
    is_self = u["id"] == g.user["id"]
    if request.method == "POST":
        if request.form.get("do") == "reset":
            if is_self:
                abort(400)
            password = _temporary_password()
            with transaction(db):
                auth.set_password(db, user_id, password, must_change=True)
                log("password_reset", u["username"])
            return _users_page(fresh={"who": u["username"], "password": password})
        name = request.form.get("display_name", "").strip()
        # An administrator cannot lock themselves out, so there is always at least one.
        role = u["role"] if is_self else request.form.get("role")
        active = 1 if is_self else int(request.form.get("active") == "1")
        if not name or len(name) > 80 or role not in auth.ROLES:
            abort(400)
        with transaction(db):
            db.execute("UPDATE user SET display_name = ?, role = ?, active = ?, "
                       "login_version = login_version + (active <> ?) WHERE id = ?", (name, role, active, active, user_id))
            _set_access(db, user_id)
            log("user_changed", f"{u['username']} ({role}{'' if active else ', off'})")
        flash(t("form.saved"), "ok")
        return redirect(url_for("admin.users"))
    access = {r["orchard_id"] for r in db.execute("SELECT orchard_id FROM orchard_access WHERE user_id = ?", (user_id,))}
    return render_template("settings_user.html", u=u, access=access, orchards=queries.orchards(), roles=auth.ROLES)


# ------------------------------------------------------------ devices (FR-18)
def _devices_page(error=None, fresh=None):
    db = get_db()
    devices = db.execute("SELECT d.*, u.display_name AS owner FROM device d JOIN user u ON u.id = d.owner_id "
                         "ORDER BY d.active DESC, d.device_id").fetchall()
    owners = db.execute("SELECT id, display_name FROM user WHERE active = 1 AND role IN ('grower', 'admin') "
                        "ORDER BY role = 'admin', display_name").fetchall()
    return render_template("settings_devices.html", devices=devices, owners=owners, error=error, fresh=fresh), \
        400 if error else 200


@bp.route("/devices", methods=["GET", "POST"])
@auth.needs("admin")
def devices():
    if request.method == "GET":
        return _devices_page()
    db, do, token = get_db(), request.form.get("do"), auth.new_device_token()
    if do == "add":
        device_id = request.form.get("device_id", "").strip()
        owner = db.execute("SELECT id FROM user WHERE id = ? AND active = 1 AND role IN ('grower', 'admin')",
                           (request.form.get("owner", type=int),)).fetchone()
        if not scan_import.SAFE_ID.fullmatch(device_id) or not owner:
            return _devices_page(t("dev.bad"))
        try:
            with transaction(db):
                db.execute("INSERT INTO device (device_id, owner_id, token_hash, created_at) VALUES (?, ?, ?, ?)",
                           (device_id, owner["id"], auth.hash_token(token), now_utc()))
                log("device_added", device_id)
        except sqlite3.IntegrityError:
            return _devices_page(t("dev.taken"))
        return _devices_page(fresh={"who": device_id, "token": token})

    row = db.execute("SELECT * FROM device WHERE id = ?", (request.form.get("id", type=int),)).fetchone() or abort(404)
    if do == "revoke":
        with transaction(db):
            db.execute("UPDATE device SET active = 0 WHERE id = ?", (row["id"],))
            log("device_revoked", row["device_id"])
        return redirect(url_for("admin.devices"))
    if do == "renew":  # the old token stops working at once
        with transaction(db):
            db.execute("UPDATE device SET active = 1, token_hash = ? WHERE id = ?", (auth.hash_token(token), row["id"]))
            log("device_renewed", row["device_id"])
        return _devices_page(fresh={"who": row["device_id"], "token": token})
    return abort(400)


# ------------------------------------------------------------ orchards and activity
@bp.route("/orchards", methods=["GET", "POST"])
@auth.needs("admin")
def orchards():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        db = get_db()
        row = db.execute("SELECT * FROM orchard WHERE id = ?", (request.form.get("id", type=int),)).fetchone() or abort(404)
        if not name or len(name) > 100:
            abort(400)
        with transaction(db):
            db.execute("UPDATE orchard SET name = ? WHERE id = ?", (name, row["id"]))
            log("orchard_renamed", row["orchard_id"])
        flash(t("form.saved"), "ok")
        return redirect(url_for("admin.orchards"))
    return render_template("settings_orchards.html", orchards=queries.orchards())


@bp.get("/activity")
@auth.needs("admin")
def activity():
    return render_template("settings_activity.html",
                           rows=get_db().execute("SELECT * FROM activity ORDER BY id DESC LIMIT 300").fetchall())
