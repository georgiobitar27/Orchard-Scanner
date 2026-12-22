-- Orchard Scanner dashboard database (SQLite)
-- Tables follow section 6.7 of the Part 1 report: Session, Frame, Detection, Disease,
-- plus Orchard and Setting kept on the server.

CREATE TABLE IF NOT EXISTS orchard (
    orchard_id   TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    location     TEXT,
    center_lat   REAL,
    center_lon   REAL
);

CREATE TABLE IF NOT EXISTS session (
    session_id   TEXT PRIMARY KEY,
    orchard_id   TEXT NOT NULL REFERENCES orchard(orchard_id),
    device_id    TEXT NOT NULL,
    started_at   TEXT NOT NULL,          -- ISO 8601
    ended_at     TEXT,
    model_name   TEXT,
    threshold    REAL NOT NULL,          -- confidence threshold used on the device
    uploaded_at  TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'uploaded'
);

CREATE TABLE IF NOT EXISTS frame (
    frame_id     TEXT PRIMARY KEY,       -- session_id + '/' + device frame id
    session_id   TEXT NOT NULL REFERENCES session(session_id) ON DELETE CASCADE,
    camera       TEXT NOT NULL,          -- chest_left, chest_right, head
    captured_at  TEXT NOT NULL,
    lat          REAL,
    lon          REAL,
    image_path   TEXT,                   -- relative to the uploads folder
    blurred      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS detection (
    detection_id INTEGER PRIMARY KEY AUTOINCREMENT,
    frame_id     TEXT NOT NULL REFERENCES frame(frame_id) ON DELETE CASCADE,
    class        TEXT NOT NULL,          -- healthy, scab, other_disease
    confidence   REAL NOT NULL,          -- 0..1, top-1 probability
    feedback     TEXT                    -- NULL, 'confirmed' or 'rejected'
);

CREATE TABLE IF NOT EXISTS disease (
    name         TEXT PRIMARY KEY,       -- matches detection.class
    title_en     TEXT NOT NULL,
    title_ar     TEXT,
    description  TEXT,
    advice_en    TEXT,
    advice_ar    TEXT,
    source       TEXT
);

CREATE TABLE IF NOT EXISTS setting (
    key          TEXT PRIMARY KEY,
    value        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_frame_session ON frame(session_id);
CREATE INDEX IF NOT EXISTS idx_detection_frame ON detection(frame_id);
