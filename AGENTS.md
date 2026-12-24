# Agent notes for pics

For AI agents, not humans; humans read [README.md](README.md). Keep this short: one line per rule, with the reasons in `docs/`. Paths are under `server/src/pics/` and `web/src/lib/` unless they start at the root.

## Photos and storage

- Only `storage/` talks to a backend, and only `Storage.delete()` deletes. A new backend must pass `server/tests/test_storage_contract.py`. [storage.md](docs/storage.md)
- Every multi-step operation must be safe to re-run after a crash at any step; add a test when you add one. [storage.md](docs/storage.md#safe-to-re-run)
- An operation that moves or deletes many files goes through `FileOps` (`hub/trash/ops.py`), and the web starts it with `fileOps.start`. [storage.md](docs/storage.md#one-operation-at-a-time)
- Only `retire_purged_photos` (`hub/trash/purge.py`) deletes a photo whose files were purged. [storage.md](docs/storage.md#duplicates)
- `in_trash` and `live_photo()` (`hub/trash/plan.py`) and the web's `isInTrash` (`cull/labels.ts`) are one rule and must agree; `hasTrashedFile` is looser on purpose. [storage.md](docs/storage.md#photos-with-nothing-left-on-the-nas)

## What guests see

- `hub/share/access.py` alone decides what a guest may see; never infer sharing from folders. [security.md](docs/security.md#who-sees-what)
- `hub/photos/covers.py` alone decides an event's cover. [security.md](docs/security.md#who-sees-what)
- `hub/photos/order.py` alone defines photo order. Never show a guest the star ratings or a sort control.
- Owner text becomes markup on a guest page only through `hub/share/notice.py`.
- `hub/stats/` holds counts only: never store an address, cookie, device id or raw user agent there. [security.md](docs/security.md#activity-counts)
- Rate limits live only in `limited()` (`hub/ratelimit.py`). [security.md](docs/security.md#rate-limits)
- Owner routes go on the `owner` router in `hub/app.py`. Never mount an owner or login route in `create_guest_app`. [security.md](docs/security.md#two-ports)

## Database, settings and web

- The database must stay disposable, and never holds a secret. [architecture.md](docs/architecture.md#the-database-is-disposable)
- After changing the schema, a setting or a route, follow [architecture.md](docs/architecture.md#changing-things). Never edit `docs/config.md` or `web/openapi/` by hand.
- Add shortcuts and decision buttons only in the tables [web.md](docs/web.md#shortcuts) names.
- State kept across a reload goes through `session.ts`; never use `sessionStorage` directly. [web.md](docs/web.md#remembering-your-place)

## Working here

- Run `./check` before you finish.
- Fix a gap you find in the same change, with its docs, unless the fix needs the owner's decision; then name the decision.
- Don't add an ML model or a service, or change face and number recognition, unless the owner asks.
- Test against the copyparty the tests start, never a real server.
- Never commit photos, faces or databases; `benchmark-photos/` holds real people and is gitignored.
