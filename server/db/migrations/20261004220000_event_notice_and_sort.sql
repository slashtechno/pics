-- migrate:up
-- How a gallery presents itself: the notice under its title, and which order its photos come in.
-- `sort` is 'best' or 'time'; see hub/photos/order.py.
ALTER TABLE events ADD COLUMN notice TEXT NOT NULL DEFAULT '';
ALTER TABLE events ADD COLUMN sort TEXT NOT NULL DEFAULT 'best';

-- migrate:down
ALTER TABLE events DROP COLUMN notice;
ALTER TABLE events DROP COLUMN sort;
