-- Orchard Scanner database (SQLite).
-- session, frame, detection and disease follow the data model in the Part 1 report.
-- "Needs review" is NOT a column: it is computed by rules.pin_for() whenever it is read,
-- so changing the threshold immediately re-colours old scans too.
-- All times are stored in UTC, as 2027-04-10T06:15:00Z.

CREATE TABLE user (
    id                   INTEGER PRIMARY KEY,
    username             TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name         TEXT NOT NULL,
    password_hash        TEXT NOT NULL,
    role                 TEXT NOT NULL CHECK (role IN ('grower', 'agronomist', 'admin')),
    lang                 TEXT NOT NULL DEFAULT 'en' CHECK (lang IN ('en', 'ar')),
    active               INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 1,
    -- Raised on password change or when switched off: every older login cookie stops working.
    login_version        INTEGER NOT NULL DEFAULT 1,
    created_at           TEXT NOT NULL
);

CREATE TABLE orchard (
    id         INTEGER PRIMARY KEY,
    orchard_id TEXT NOT NULL UNIQUE,      -- the ID the wearable sends
    name       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE orchard_access (
    user_id    INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
    orchard_id INTEGER NOT NULL REFERENCES orchard(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, orchard_id)
) WITHOUT ROWID;

CREATE TABLE device (
    id           INTEGER PRIMARY KEY,
    device_id    TEXT NOT NULL UNIQUE,    -- the ID inside scan.json
    owner_id     INTEGER NOT NULL REFERENCES user(id),
    token_hash   TEXT NOT NULL UNIQUE,    -- SHA-256; the token itself is shown once and never stored
    active       INTEGER NOT NULL DEFAULT 1,
    created_at   TEXT NOT NULL,
    last_seen_at TEXT
);

CREATE TABLE session (                    -- one scan of one orchard
    id               INTEGER PRIMARY KEY,
    session_id       TEXT NOT NULL UNIQUE,
    orchard_id       INTEGER NOT NULL REFERENCES orchard(id),
    device_id        TEXT NOT NULL,
    started_at       TEXT NOT NULL,
    ended_at         TEXT,
    model            TEXT,
    device_threshold REAL NOT NULL,       -- what the wearable used; for the record only
    simulated        INTEGER NOT NULL DEFAULT 0,
    status           TEXT NOT NULL DEFAULT 'stored',
    manifest_hash    TEXT NOT NULL,       -- SHA-256 of scan.json, to recognise a repeat upload
    uploaded_at      TEXT NOT NULL,
    uploaded_by      TEXT NOT NULL        -- 'device:<id>' or 'user:<name>'
);
CREATE INDEX session_by_orchard ON session(orchard_id, started_at);

CREATE TABLE deleted_session (            -- so a device that retries cannot bring a deleted scan back
    session_id TEXT PRIMARY KEY,
    deleted_at TEXT NOT NULL
);

CREATE TABLE frame (
    id               INTEGER PRIMARY KEY,
    session_id       INTEGER NOT NULL REFERENCES session(id) ON DELETE CASCADE,
    frame_id         TEXT NOT NULL,
    camera           TEXT NOT NULL CHECK (camera IN ('chest_left', 'chest_right', 'head')),
    captured_at      TEXT NOT NULL,
    lat              REAL,                -- where the wearer stood, not where the tree is
    lon              REAL,
    image_path       TEXT,                -- relative to the uploads folder, chosen by the server
    image_deleted_at TEXT,
    blurred          INTEGER NOT NULL DEFAULT 0,
    UNIQUE (session_id, frame_id)
);

-- One frame can have several detections. Today the wearable sends one per frame; when
-- bounding boxes arrive (FR-20) each box becomes a row here with its own coordinates.
CREATE TABLE detection (
    id          INTEGER PRIMARY KEY,
    frame_id    INTEGER NOT NULL REFERENCES frame(id) ON DELETE CASCADE,
    class       TEXT NOT NULL CHECK (class IN ('healthy', 'scab', 'other_disease')),
    confidence  REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    feedback    TEXT CHECK (feedback IN ('confirmed', 'rejected')),
    label       TEXT CHECK (label IN ('healthy', 'scab', 'other_disease')),  -- what the person saw
    reviewed_by INTEGER REFERENCES user(id),
    reviewed_at TEXT
);
CREATE INDEX detection_by_frame ON detection(frame_id);

CREATE TABLE review_log (                 -- every answer ever given, never overwritten
    id           INTEGER PRIMARY KEY,
    detection_id INTEGER NOT NULL REFERENCES detection(id) ON DELETE CASCADE,
    user_id      INTEGER NOT NULL REFERENCES user(id),
    label        TEXT,                    -- NULL = the answer was taken back
    at           TEXT NOT NULL
);

CREATE TABLE disease (
    name           TEXT PRIMARY KEY,
    description_en TEXT NOT NULL DEFAULT '',
    description_ar TEXT NOT NULL DEFAULT '',
    advice_en      TEXT NOT NULL DEFAULT '',   -- empty = not written yet: the page shows a marked placeholder
    advice_ar      TEXT NOT NULL DEFAULT '',
    source         TEXT NOT NULL DEFAULT '',
    updated_by     INTEGER REFERENCES user(id),
    updated_at     TEXT
);

CREATE TABLE advice_log (                 -- earlier versions, so a bad edit can be traced and undone
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL REFERENCES disease(name),
    advice_en  TEXT NOT NULL,
    advice_ar  TEXT NOT NULL,
    source     TEXT NOT NULL,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    at         TEXT NOT NULL
);

CREATE TABLE setting (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE login_failure (
    username TEXT NOT NULL COLLATE NOCASE,
    address  TEXT NOT NULL,
    at       REAL NOT NULL                -- Unix time
);
CREATE INDEX login_failure_by_time ON login_failure(at);

CREATE TABLE activity (
    id     INTEGER PRIMARY KEY,
    at     TEXT NOT NULL,
    who    TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
