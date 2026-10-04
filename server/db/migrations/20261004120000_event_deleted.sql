-- migrate:up
ALTER TABLE events ADD COLUMN deleted BOOLEAN NOT NULL DEFAULT 0;

-- migrate:down
ALTER TABLE events DROP COLUMN deleted;
