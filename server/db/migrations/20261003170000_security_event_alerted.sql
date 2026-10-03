-- migrate:up
ALTER TABLE security_events ADD COLUMN alerted BOOLEAN NOT NULL DEFAULT 0;

-- migrate:down
ALTER TABLE security_events DROP COLUMN alerted;
