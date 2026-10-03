# proofs

Cull event photos, keep only the files worth keeping, and let the people in them find their own photos by selfie or jersey number, without DMs.

- **Import** (on your Mac): reads the memory card, finds faces, jersey numbers, bursts and bad exposure, and uploads to the NAS (copyparty) with verified checksums.
- **Cull** (in the browser): keyboard-driven review with bursts stacked. Per photo: keep both, JPEG only, RAW only, or reject. Culled files go to a trash that empties itself after 14 days.
- **Share**: one link and QR code per event. Guests see only photos you explicitly shared, find them by selfie or number, and download a watermarked, smaller copy.

## Run it

Needs [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh) and exiftool (`brew install exiftool`).

1. Copy the settings below into `proofs.env` in your config folder (`uv run --project server proofs --help` prints the path). Every setting is in [docs/config.md](docs/config.md).

   ```sh
   COPYPARTY_URL="http://10.0.0.2:3923 http://nas.local:3923"  # direct cable first, then LAN
   COPYPARTY_PASSWORD=...           # the photos service account
   IMPORTER_HUB_URL="http://10.0.0.2:8100 http://nas.local:8100"
   IMPORTER_HUB_PASSWORD=...        # same as the hub's HUB_PASSWORD
   ```

2. Import a memory card: `uv run --project server proofs importer`. It opens the import page in your browser. The first run builds the web app and downloads the face model (about 280 MB).

The hub is meant to run next to copyparty on the NAS; see [docs/deploy.md](docs/deploy.md). To run one locally for development: `uv run --project server proofs hub`, with `HUB_*` settings, and `bun run dev` in `web/` for live reload.

## Tests

`uv run --project server pytest`. Tests start their own copyparty. `uv run --project server proofs gen` regenerates docs/config.md and the API schemas after changing settings or routes; a test fails if you forget.

## Docs

| Doc | Covers | Code |
|---|---|---|
| [architecture.md](docs/architecture.md) | What runs where, why, and how fast | `server/src/proofs/hub/app.py`, `importer/app.py` |
| [storage.md](docs/storage.md) | NAS volumes and permissions, trash, backups, duplicates | `copyparty.py`, `hub/trash/` |
| [importing.md](docs/importing.md) | Analysis: faces, numbers, bursts, exposure, RAW previews | `analysis/`, `importer/pipeline.py` |
| [security.md](docs/security.md) | Who can see what, alerts, canary | `hub/auth.py`, `hub/share/`, `hub/security/` |
| [deploy.md](docs/deploy.md) | Running the hub, exposing share links, backups, recovery | `Dockerfile` |
| [config.md](docs/config.md) | Every setting (generated) | `config.py` |
