-- migrate:up
-- The photo that stands for an event on the home page and the dashboard. NULL: the event picks its
-- newest itself. Deliberately not a foreign key: photos cascade from events, and a picked id that
-- outlives its photo (purged from the trash) has to read as "no pick" rather than constrain that.
ALTER TABLE events ADD COLUMN cover_photo_id INTEGER;

-- migrate:down
ALTER TABLE events DROP COLUMN cover_photo_id;
