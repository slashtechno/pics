-- migrate:up
-- What the owner can change from the web UI, as an overlay: every column nullable, and a NULL
-- (or the whole row) means "use the deploy-time config value". The database is disposable, so
-- losing it reverts to the config instead of losing a setting. No secrets belong here.
CREATE TABLE runtime_settings (
    id INTEGER PRIMARY KEY DEFAULT 1,           -- one row, id 1
    watermark_text TEXT,                        -- NULL: the config value; '' : no text
    artist TEXT,
    trash_days INTEGER,
    backups_keep INTEGER
);

-- migrate:down
DROP TABLE runtime_settings;