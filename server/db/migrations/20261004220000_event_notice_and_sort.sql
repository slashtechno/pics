-- migrate:up
-- How a gallery presents itself: the notice under its title, and which order its photos come in.
-- `sort` is 'best' (stars first, unrated last, ties by capture time) or 'time'; it is the default a
-- gallery opens in, and both the owner and a guest can flip it for the visit they are looking at.
ALTER TABLE events ADD COLUMN notice TEXT NOT NULL DEFAULT '';
ALTER TABLE events ADD COLUMN sort TEXT NOT NULL DEFAULT 'best';

-- migrate:down
ALTER TABLE events DROP COLUMN notice;
ALTER TABLE events DROP COLUMN sort;
