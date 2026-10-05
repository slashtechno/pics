-- migrate:up
-- One address per event, not a random token *and* an optional slug. The address lives in the column
-- that already held the random link: SQLite can't drop a UNIQUE column in place, and rebuilding the
-- events table would mean dropping a parent table that photos cascade from — not worth it for a name.
-- A name the owner picks overwrites that column; the values it answered to before move to `aliases`,
-- so a link already handed out keeps working, and removing one alias is how a link is revoked.
-- Both are plain CSV ("a,b"), wrapped in commas only when matching.
ALTER TABLE events ADD COLUMN aliases TEXT NOT NULL DEFAULT '';
UPDATE events SET aliases = CASE
    WHEN slug IS NOT NULL AND slug != '' AND slug_aliases != '' THEN share_token || ',' || trim(slug_aliases, ',')
    WHEN slug IS NOT NULL AND slug != '' THEN share_token
    ELSE trim(slug_aliases, ',')
  END;
UPDATE events SET share_token = slug WHERE slug IS NOT NULL AND slug != '';
DROP INDEX ix_events_slug;
ALTER TABLE events DROP COLUMN slug;
ALTER TABLE events DROP COLUMN slug_aliases;

-- migrate:down
-- The split can't be recovered exactly (nothing records which values were names), so the address
-- stays in the token column, where the old code will keep resolving it, and the aliases become the old
-- slug aliases. The names are lost; the links are not.
ALTER TABLE events ADD COLUMN slug TEXT;
CREATE UNIQUE INDEX ix_events_slug ON events (slug);
ALTER TABLE events ADD COLUMN slug_aliases TEXT NOT NULL DEFAULT '';
UPDATE events SET slug_aliases = aliases;
ALTER TABLE events DROP COLUMN aliases;
