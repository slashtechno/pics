-- migrate:up
ALTER TABLE events ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private';
UPDATE events SET visibility = 'link' WHERE link_active = 1;
ALTER TABLE events DROP COLUMN link_active;
ALTER TABLE events ADD COLUMN slug TEXT;
CREATE UNIQUE INDEX ix_events_slug ON events (slug);
ALTER TABLE events ADD COLUMN slug_aliases TEXT NOT NULL DEFAULT '';

-- migrate:down
ALTER TABLE events ADD COLUMN link_active BOOLEAN NOT NULL DEFAULT 0;
UPDATE events SET link_active = 1 WHERE visibility = 'link';
ALTER TABLE events DROP COLUMN visibility;
ALTER TABLE events DROP COLUMN slug_aliases;
DROP INDEX ix_events_slug;
ALTER TABLE events DROP COLUMN slug;