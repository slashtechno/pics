-- migrate:up
-- Paths no longer carry the volume's name (/photos/2026-10-03 Game/DSC_0001.JPG becomes 2026-10-03 Game/DSC_0001.JPG),
-- so renaming a volume never touches the data. Every event folder is one name directly inside the volume, so the
-- volume is whatever comes before the last "/" (in SQLite: rtrim with the folder's non-slash characters).
UPDATE photo_files SET path = substr(path, 1 + length((
    SELECT rtrim(e.folder, replace(e.folder, '/', '')) FROM photos p JOIN events e ON e.id = p.event_id WHERE p.id = photo_files.photo_id
)))
WHERE path LIKE '/%';

-- A trashed file sits at <trash volume>/<its folder>/<id>-<its name>.
UPDATE photo_files SET trash_path =
    rtrim(path, replace(path, '/', '')) || id || '-' || substr(path, 1 + length(rtrim(path, replace(path, '/', ''))))
WHERE trash_path LIKE '/%' AND path IS NOT NULL;

UPDATE events SET folder = substr(folder, 1 + length(rtrim(folder, replace(folder, '/', '')))) WHERE folder LIKE '/%';

-- migrate:down
-- Not reversible: the volume names are configuration, and the old values are gone. Restore a pics-*.db snapshot.
SELECT 1;
