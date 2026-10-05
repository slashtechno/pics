# Agent notes for pics

For AI agents, not humans; humans read README.md. Keep this short: one line per rule, details live in docs/.

- Never weaken the storage safety model: the service account has no delete on `/photos`, `copyparty.py` refuses deletes outside the trash volume, and uploads go through `_incoming/` with a checksum. See docs/storage.md.
- A guest sees a photo only if the link is on, the owner shared it, and it isn't rejected. All of that lives in `hub/share/access.py`; never infer sharing from folders or anything else. See docs/security.md.
- An event's cover is always a photo guests may see — you and guests see the same picture. Three places keep that true and nothing else may touch `cover_photo_id`: `hub/photos/covers.py` decides, `events/routes.py` refuses to set an invisible one, `photos/routes.py` clears it when the photo stops being shared.
- Nothing shared means nothing to show: no cover, and no entry on the public home page (`hub/share/routes.py`). Don't list an event guests would find empty.
- Limits live in `hub/ratelimit.py` — one middleware, one `limited(path)` table — and only calls that *do work* get one: a download's render, a selfie search's face model, a login. Never limit a read: a whole wifi shares one public IP and a gallery is hundreds of thumbnails at once, which is exactly the bug that table prevents. A refusal must carry `Retry-After` and say how long.
- A guest never learns your star ratings and never chooses an order: `hub/photos/order.py` is the only definition of the two orders, the event's `sort` setting decides, and no guest payload carries either. Don't add a guest-facing sort control.
- The notice is the only owner text a guest page draws as markup, and only because two libraries sanitize it (markdown-it with raw HTML off, then an nh3 whitelist). Never put owner text into a template any other way — `hub/share/notice.py` is the whole path.
- Every multi-step operation must be safe to re-run after a crash at any step; add a test when you add one. See docs/storage.md.
- Owner routes go on the `owner` router in `hub/app.py`; the only public paths are `PUBLIC_API_PREFIXES` in that file (one declaration, not a list to keep in step). Two tests enforce it: `test_every_non_public_route_requires_login` (nothing outside that list is reachable unauthenticated) and `test_every_route_on_the_guest_surface_is_a_public_one` (the tunnel-facing app compiles no other route at all).
- `create_guest_app` (same file) is the tunnel-facing surface on `HUB_PUBLIC_PORT`: it mounts the share + portfolio routers only, and must never gain an owner or login route — that structural split is the whole exposure model (docs/security.md). `test_the_guest_surface_has_no_owner_routes` enforces it.
- The database is disposable: anything it holds must be re-derivable by `pics reindex` or be access state that fails safe (private). The runtime settings (`hub/settings_runtime.py`) store only overrides of the deploy-time config — that's how they fail safe too; never put secrets in the DB. See docs/architecture.md.
- Schema changes: a new dbmate file in `server/db/migrations/` (plain SQL, up and down) plus the SQLAlchemy model; `test_migrations_match_the_models` checks they agree.
- After changing settings or routes, run `uv run pics gen` (docs/config.md and `web/openapi/` are generated).
- Keep it simple: no new ML models or services without the owner asking. Test against a real copyparty (tests start one), never against the real NAS.
- Never commit photos, faces or databases; `benchmark-photos/` holds real people and is gitignored.
