-- migrate:up
-- Anonymous counters for the Activity panel: one row per event, photo (0 = the whole event), day, kind
-- and label, holding how many times it happened. No address, cookie or device id is ever stored, so
-- nothing here can say who a visitor was. See docs/security.md.
CREATE TABLE stats (
    event_id INTEGER NOT NULL REFERENCES events (id) ON DELETE CASCADE,
    photo_id INTEGER NOT NULL DEFAULT 0,
    day DATE NOT NULL,
    kind TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (event_id, photo_id, day, kind, label)
);

-- migrate:down
DROP TABLE stats;
