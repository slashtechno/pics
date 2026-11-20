# Agent notes for pics

For AI agents, not humans; humans read README.md. Keep this short: one line per rule, the reasons live in docs/.

- Storage safety: the service account can't delete from `/photos`; only `Storage.delete()` (`storage/base.py`) deletes, and only under the trash volume; uploads go through `_incoming/` with a checksum. Nothing outside `server/src/pics/storage/` talks to a backend, and a new backend must pass `tests/test_storage_contract.py`. See docs/storage.md.
- A file operation that can take more than a moment (moves or deletes many files) goes through `FileOps` (`hub/trash/ops.py`): one at a time, progress held by the server so a reload loses nothing, the web starts it with `fileOps.start`. See docs/storage.md.
- A photo's file hashes outlive it: only `retire_purged_photos` (`hub/trash/purge.py`) deletes a photo whose files were purged, and it records them in `PurgedFile` first. Re-import skips them unless asked (`reimport`). See docs/storage.md.
- "Nothing of this photo is left on the NAS" has three copies that must agree: `in_trash` and `live_photo()` (`hub/trash/plan.py`) and the web's `isInTrash` (`cull/labels.ts`); event figures and frozen-photo edits use only those, while the In trash filter's `hasTrashedFile` is deliberately looser (any file in the trash). See docs/storage.md.
- A cull key and its button come from one entry: decisions from `DECISIONS`, the other letters a button also shows from `KEY` (`cull/keyboard.ts`), and the buttons for any set of photos from `choices()` (`cull/labels.ts`). See docs/web.md.
- Every multi-step operation must be safe to re-run after a crash at any step; add a test when you add one. See docs/storage.md.
- State worth keeping across a reload (the cull place, drafts) goes through `web/src/lib/session.ts` with a pure parser that treats anything unexpected as no memory, and a test; never read sessionStorage directly. See docs/web.md.
- A guest sees a photo only if the link is on, the owner shared it, and it isn't rejected. `hub/share/access.py` is the only place that decides; never infer sharing from folders. See docs/security.md.
- An event's cover is always a photo guests may see, and nothing shared means no cover and no home-page listing. `hub/photos/covers.py` decides, `events/routes.py` and `photos/routes.py` enforce; nothing else touches `cover_photo_id`. See docs/security.md.
- A guest never sees star ratings and never chooses an order: `hub/photos/order.py` is the only definition of the two orders. Don't add a guest sort control.
- Owner text reaches a guest page as markup only through `hub/share/notice.py`.
- Activity counts only ever hold counts: never store an address, cookie, device id or raw user agent in `hub/stats/`, and count through `Stats` only. See docs/security.md.
- Limits live only in `hub/ratelimit.py` (`limited(path)`), only on calls that do work, never on reads; a refusal carries `Retry-After`. See docs/security.md.
- Owner routes go on the `owner` router in `hub/app.py`; the only public paths are `PUBLIC_API_PREFIXES`. `create_guest_app` lists what the tunnel-facing surface mounts and must never gain an owner or login route. Enforced by `test_every_non_public_route_requires_login`, `test_every_route_on_the_guest_surface_is_a_public_one` and `test_the_guest_surface_has_no_owner_routes`.
- The database is disposable: everything in it is re-derivable by `pics reindex` or is access state that fails safe (private). Runtime settings store only overrides of the config; never put secrets in the database. See docs/architecture.md.
- Schema changes: a new dbmate file in `server/db/migrations/` (up and down) plus the SQLAlchemy model; `test_migrations_match_the_models` checks they agree.
- After changing settings or routes, run `uv run pics gen` (docs/config.md and `web/openapi/` are generated).
- Fix a gap you find, don't defer it: if the fix is a few lines (an fsync, a missing guard, a sweep), do it in the same change with its docs. Only leave one when the fix needs a decision from the owner, and say which decision.
- Keep it simple: no new ML models or services without the owner asking, and leave the face and number recognition behavior alone (the owner is happy with it). Test against a real copyparty (tests start one), never the real NAS.
- Never commit photos, faces or databases; `benchmark-photos/` holds real people and is gitignored.
