-- migrate:up
-- One website + one Instagram become a list of profile links (text, url, whether the watermark carries it). The
-- per-event choice of lines goes with the two fields; a link is on the watermark of every event that has one.
ALTER TABLE runtime_settings ADD COLUMN links TEXT;
UPDATE runtime_settings SET links = (
    SELECT NULLIF(json_group_array(json_object('text', text, 'url', url, 'watermark', json('true'))), '[]')
    FROM (
        SELECT host AS text, 'https://' || host AS url FROM (
            SELECT rtrim(replace(replace(replace(trim(website), 'https://', ''), 'http://', ''), 'www.', ''), '/') AS host
            FROM runtime_settings
        ) WHERE host != ''
        UNION ALL
        SELECT '@' || handle, 'https://instagram.com/' || handle FROM (
            SELECT trim(replace(replace(replace(replace(trim(instagram), 'https://', ''), 'http://', ''), 'www.', ''), 'instagram.com/', ''), '@/') AS handle
            FROM runtime_settings
        ) WHERE handle != ''
    )
);
ALTER TABLE runtime_settings DROP COLUMN website;
ALTER TABLE runtime_settings DROP COLUMN instagram;
ALTER TABLE events DROP COLUMN watermark_website;
ALTER TABLE events DROP COLUMN watermark_instagram;

-- migrate:down
-- The links come back as empty fields: they don't map back onto one website and one Instagram.
ALTER TABLE events ADD COLUMN watermark_instagram BOOLEAN NOT NULL DEFAULT 1;
ALTER TABLE events ADD COLUMN watermark_website BOOLEAN NOT NULL DEFAULT 1;
ALTER TABLE runtime_settings ADD COLUMN instagram TEXT;
ALTER TABLE runtime_settings ADD COLUMN website TEXT;
ALTER TABLE runtime_settings DROP COLUMN links;
