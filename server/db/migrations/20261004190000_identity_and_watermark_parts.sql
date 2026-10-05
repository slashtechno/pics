-- migrate:up
-- One website + one Instagram, set once in the settings; the old single watermark text becomes the website.
ALTER TABLE runtime_settings ADD COLUMN website TEXT;
ALTER TABLE runtime_settings ADD COLUMN instagram TEXT;
UPDATE runtime_settings SET website = watermark_text WHERE watermark_text IS NOT NULL;
ALTER TABLE runtime_settings DROP COLUMN watermark_text;

-- Per event: which of the two the watermark carries (off by default is the event's `watermark` flag).
ALTER TABLE events ADD COLUMN watermark_website BOOLEAN NOT NULL DEFAULT 1;
ALTER TABLE events ADD COLUMN watermark_instagram BOOLEAN NOT NULL DEFAULT 1;

-- migrate:down
ALTER TABLE events DROP COLUMN watermark_instagram;
ALTER TABLE events DROP COLUMN watermark_website;
ALTER TABLE runtime_settings ADD COLUMN watermark_text TEXT;
UPDATE runtime_settings SET watermark_text = website WHERE website IS NOT NULL;
ALTER TABLE runtime_settings DROP COLUMN instagram;
ALTER TABLE runtime_settings DROP COLUMN website;
