"""Database connection, first-run setup, settings and the activity log."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from flask import current_app, g

from . import rules

SCHEMA_VERSION = 1

DEFAULT_SETTINGS = {
    "threshold": str(rules.DEFAULT_THRESHOLD),
    "max_upload_mb": "1000",
}

# Descriptions say what the disease looks like (Part 1 report, sections 2 and 3.10).
# Advice stays empty on purpose: only an agronomist may write it.
DISEASES = [
    ("scab",
     "A fungal disease (Venturia inaequalis). It shows as olive-green to dark brown, velvety spots on leaves and fruit.",
     "مرض فطري (Venturia inaequalis) يظهر على شكل بقع مخملية لونها من الأخضر الزيتوني إلى البني الداكن على الأوراق والثمار.",
     "Description: Part 1 report, sections 2 and 3.10"),
    ("other_disease",
     "Damage that does not look like scab, or a photo the model was unsure about. The model cannot name the cause.",
     "ضرر لا يشبه الجرب، أو صورة لم يكن النموذج متأكداً منها. لا يستطيع النموذج تحديد السبب.",
     "Description: Part 1 report, section 9.3"),
]


def now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path):
    # isolation_level=None: Python never opens a transaction behind our back. We use transaction().
    db = sqlite3.connect(path, timeout=20, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.create_function("pin_for", 4, rules.pin_for, deterministic=True)
    return db


def init_db(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = connect(path)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            db.execute("PRAGMA journal_mode = WAL")  # people can read while a scan is being stored
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
            db.executemany("INSERT INTO setting VALUES (?, ?)", DEFAULT_SETTINGS.items())
            db.executemany(
                "INSERT INTO disease (name, description_en, description_ar, source) VALUES (?, ?, ?, ?)", DISEASES)
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        elif version != SCHEMA_VERSION:
            raise RuntimeError(f"{path} has schema version {version}, but this code needs {SCHEMA_VERSION}")
    finally:
        db.close()


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction(db):
    """Everything inside happens, or nothing does."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield db
    except BaseException:
        db.execute("ROLLBACK")
        raise
    db.execute("COMMIT")


def get_setting(key):
    row = get_db().execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else DEFAULT_SETTINGS[key]


def set_setting(key, value):
    get_db().execute("INSERT INTO setting VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                     (key, str(value)))


def get_threshold():
    return float(get_setting("threshold"))


def log(action, detail="", who=None):
    """Record who did what. Never pass passwords, tokens or coordinates."""
    if who is None:
        who = g.user["username"] if g.get("user") else "-"
    get_db().execute("INSERT INTO activity (at, who, action, detail) VALUES (?, ?, ?, ?)",
                     (now_utc(), who, action, detail[:300]))
