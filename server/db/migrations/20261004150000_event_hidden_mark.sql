-- migrate:up
ALTER TABLE events ADD COLUMN hidden_mark BOOLEAN NOT NULL DEFAULT 0;

-- migrate:down
ALTER TABLE events DROP COLUMN hidden_mark;