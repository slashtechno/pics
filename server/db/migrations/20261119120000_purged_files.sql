-- migrate:up
-- A photo whose every file was purged from the trash used to stay as a record, with its faces and numbers, only so
-- that importing the same files again would skip them. The record is now just the hashes: the photo goes.
CREATE TABLE purged_files (
    sha256 TEXT NOT NULL PRIMARY KEY
);

-- Convert the ones already there. Children go first and explicitly: whether SQLite enforces ON DELETE CASCADE depends
-- on a per-connection pragma that cannot be set inside this transaction.
CREATE TEMP TABLE gone AS
    SELECT id AS photo_id FROM photos WHERE id NOT IN (SELECT photo_id FROM photo_files WHERE state != 'deleted');
INSERT OR IGNORE INTO purged_files (sha256) SELECT sha256 FROM photo_files WHERE photo_id IN (SELECT photo_id FROM gone);
UPDATE events SET cover_photo_id = NULL WHERE cover_photo_id IN (SELECT photo_id FROM gone);
-- Their preview folders are left for the hub's hourly sweep (`Previews.sweep_orphans`): SQL can't reach them.
-- Photo ids are reused by SQLite once the highest one is deleted, and stats has no foreign key to photos.
DELETE FROM stats WHERE photo_id IN (SELECT photo_id FROM gone);
DELETE FROM faces WHERE photo_id IN (SELECT photo_id FROM gone);
DELETE FROM photo_numbers WHERE photo_id IN (SELECT photo_id FROM gone);
DELETE FROM photo_files WHERE photo_id IN (SELECT photo_id FROM gone);
DELETE FROM photos WHERE id IN (SELECT photo_id FROM gone);
DROP TABLE gone;

-- migrate:down
-- The photos deleted above do not come back: only their hashes were kept, and those go with the table.
DROP TABLE purged_files;
