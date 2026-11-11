# pics

Cull event photos, keep only the files worth keeping, and let the people in them find their own photos by selfie or jersey number, without DMs.

- **Import** (on your Mac): reads a memory card or any folder of photos, finds faces, jersey numbers, bursts and bad exposure, and uploads to the NAS (copyparty) with verified checksums.
- **Cull** (in the browser): keyboard-driven review with bursts stacked. Per photo: keep both, JPEG only, RAW only, or reject. Culled files go to a trash that empties itself after 14 days by default.
- **Export**: the RAW, the camera JPEG as it is, or a reduced and watermarked copy for Google Photos or Instagram, as a file, a zip or a phone share-sheet send ([docs/export.md](docs/export.md)).
- **Share**: one link and QR code per event. Guests see only photos you explicitly shared, find them by selfie or number, and download a watermarked, smaller copy.

## Run it

Needs [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh) and exiftool (`brew install exiftool`). Photos live in copyparty, which needs an account for pics that can't delete from the photos volume: [docs/storage.md](docs/storage.md).


1. Run `uv run --project server pics config`. It creates the settings file readable only by you (it holds passwords) and prints where it is (on macOS, `~/Library/Application Support/pics/config.toml`). Fill it in; every setting is in [docs/config.md](docs/config.md), and environment variables override the file.

   ```toml
   [copyparty]
   url = "http://10.0.0.2:3923 http://nas.local:3923"  # direct cable first, then LAN
   password = "..."                                       # the photos service account

   [importer]
   hub_url = "http://nas.local:8100"
   hub_password = "..."                                   # the hub's login password
   ```

2. Run `uv run --project server pics importer`. It opens the import page in your browser; everything after that happens there. The first run downloads the face model (about 280 MB).
   If it can't connect, `uv run --project server pics check` shows where each setting came from (the file, or an environment variable that overrides it) and whether the hub and Copyparty accept them, without printing any password.
3. Cull and share from the hub's own address, `http://nas.local:8100`. Log in with the hub password, or with Tinyauth when the hub is configured for it ([security.md](docs/security.md#owner-login)).

To run the hub on your Mac instead (development), add a `[hub]` table with `password` (12+ characters) and `secret_key` (`openssl rand -base64 48`), point `hub_url` at `http://127.0.0.1:8000`, and run `uv run --project server pics hub` in another terminal. Let its first start finish before importing, since both use the same model folder.

For frontend work, `bun run dev` in `web/` serves the pages with live reload against the running hub.

## Tests

`uv run --project server pytest` runs the server suite; tests start their own copyparty, and the end-to-end ones also need exiftool and the face model (without them those tests are skipped, with the reason shown by `pytest -rs`). In `web/`, `bun test` runs the pure-logic tests and `bun run check` type-checks. `uv run --project server pics gen` regenerates docs/config.md and the API schemas after changing settings or routes; a test fails if you forget.

## Docs

| Doc | Covers | Code |
|---|---|---|
| [architecture.md](docs/architecture.md) | What runs where and why, where code lives, how to change things | `server/src/pics/hub/app.py`, `importer/app.py` |
| [storage.md](docs/storage.md) | NAS volumes and permissions, trash, backups, duplicates, adding a storage backend | `storage/`, `hub/trash/`, `hub/backup.py` |
| [importing.md](docs/importing.md) | Analysis: faces, numbers, bursts, exposure, RAW previews | `analysis/`, `importer/` |
| [web.md](docs/web.md) | The web app: stack, theme, adding components | `web/src/` |
| [export.md](docs/export.md) | Downloads and exports | `hub/export/` |
| [security.md](docs/security.md) | Who can see what, what a download carries, rate limits, alerts, canary | `hub/auth.py`, `hub/ratelimit.py`, `hub/share/`, `hub/security/`, `hub/stats/`, `hub/photos/covers.py`, `hub/photos/order.py` |
| [deploy.md](docs/deploy.md) | Running the hub, ports, backups, recovery | `Dockerfile` |
| [config.md](docs/config.md) | Every setting (generated) | `config.py` |
