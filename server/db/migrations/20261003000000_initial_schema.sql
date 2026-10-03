-- migrate:up
CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    date DATE NOT NULL,
    folder TEXT NOT NULL UNIQUE,            -- copyparty path new uploads go to
    share_token TEXT NOT NULL UNIQUE,
    link_active BOOLEAN NOT NULL DEFAULT 0, -- strangers can open the link; only shared photos show
    gallery BOOLEAN NOT NULL DEFAULT 0,     -- strangers can browse every shared photo
    is_canary BOOLEAN NOT NULL DEFAULT 0,   -- decoy link that alerts when opened
    watermark BOOLEAN NOT NULL DEFAULT 1,
    reduce_downloads BOOLEAN NOT NULL DEFAULT 1, -- strangers get a smaller copy; off: full size
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE photos (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL REFERENCES events (id) ON DELETE CASCADE,
    stem TEXT NOT NULL,
    captured_at DATETIME,
    camera TEXT NOT NULL,
    serial TEXT NOT NULL,
    camera_rating INTEGER NOT NULL,
    rating INTEGER NOT NULL,
    decision TEXT NOT NULL DEFAULT 'undecided'
        CHECK (decision IN ('undecided', 'keep_both', 'keep_jpeg', 'keep_raw', 'reject')),
    shared BOOLEAN NOT NULL DEFAULT 0,
    exposure TEXT NOT NULL,
    mean_luma REAL NOT NULL,
    sharpness REAL NOT NULL,
    dhash INTEGER NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_photos_event_id ON photos (event_id);

CREATE TABLE photo_files (
    id INTEGER PRIMARY KEY,
    photo_id INTEGER NOT NULL REFERENCES photos (id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('jpeg', 'raw')),
    name TEXT NOT NULL,
    size INTEGER NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,            -- the duplicate check
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'present', 'trashed', 'deleted')),
    path TEXT,
    trash_path TEXT,
    trashed_at DATETIME
);
CREATE INDEX ix_photo_files_photo_id ON photo_files (photo_id);

CREATE TABLE faces (
    id INTEGER PRIMARY KEY,
    photo_id INTEGER NOT NULL REFERENCES photos (id) ON DELETE CASCADE,
    x REAL NOT NULL,
    y REAL NOT NULL,
    w REAL NOT NULL,
    h REAL NOT NULL,
    score REAL NOT NULL,
    embedding BLOB NOT NULL                 -- float32[512]
);
CREATE INDEX ix_faces_photo_id ON faces (photo_id);

CREATE TABLE photo_numbers (
    photo_id INTEGER NOT NULL REFERENCES photos (id) ON DELETE CASCADE,
    number TEXT NOT NULL,
    PRIMARY KEY (photo_id, number)
);
CREATE INDEX ix_photo_numbers_number ON photo_numbers (number);

CREATE TABLE security_events (
    id INTEGER PRIMARY KEY,
    at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    kind TEXT NOT NULL,
    ip TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX ix_security_events_at ON security_events (at);
CREATE INDEX ix_security_events_kind ON security_events (kind);

-- migrate:down
DROP TABLE security_events;
DROP TABLE photo_numbers;
DROP TABLE faces;
DROP TABLE photo_files;
DROP TABLE photos;
DROP TABLE events;
