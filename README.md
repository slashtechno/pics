# proofs

Cull event photos, keep only the files worth keeping, and let the people in them find their own photos by selfie or jersey number, without DMs.

- **Import** (on your Mac): reads the memory card, finds faces, jersey numbers, bursts and bad exposure, and uploads to the NAS (copyparty) with verified checksums.
- **Cull** (in the browser): keyboard-driven review with bursts stacked. Per photo: keep both, JPEG only, RAW only, or reject. Culled files go to a trash that empties itself after 14 days.
- **Export**: a zip or share-sheet send of the photos you liked, sized for Google Photos or Instagram ([docs/export.md](docs/export.md)).
- **Share**: one link and QR code per event. Guests see only photos you explicitly shared, find them by selfie or number, and download a watermarked, smaller copy.

## Run it

Needs [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh) and exiftool (`brew install exiftool`). Copyparty needs a `photos` service account with `rwm` on a `/photos` volume and `rwmd` on `/photos-trash`; see [docs/storage.md](docs/storage.md) for why.

For now the hub and the importer both run on your Mac. (The hub belongs on the NAS eventually, so share links work while the Mac sleeps; see [docs/deploy.md](docs/deploy.md).)

1. Put these in `proofs.env` in your config folder (`uv run --project server proofs --help` prints the path). Every setting is in [docs/config.md](docs/config.md).

   ```sh
   COPYPARTY_URL="http://10.0.0.2:3923 http://nas.local:3923"  # direct cable first, then LAN
   COPYPARTY_PASSWORD=...           # the photos service account
   HUB_PASSWORD=...                 # your login, 12+ characters
   HUB_SECRET_KEY=...               # openssl rand -base64 48
   IMPORTER_HUB_URL=http://127.0.0.1:8000
   IMPORTER_HUB_PASSWORD=...        # same as HUB_PASSWORD
   ```

2. Start the hub in a terminal and leave it running: `uv run --project server proofs hub`. The cull UI is at http://127.0.0.1:8000. The first start builds the web app and downloads the face model (about 280 MB); let that finish before importing, since the importer uses the same model folder.
3. To import a memory card, run `uv run --project server proofs importer` in a second terminal. It opens the import page in your browser; everything after that happens there.

For frontend work, `bun run dev` in `web/` serves the pages with live reload against the running hub.

## Tests

`uv run --project server pytest`. Tests start their own copyparty. `uv run --project server proofs gen` regenerates docs/config.md and the API schemas after changing settings or routes; a test fails if you forget.

## Docs

| Doc | Covers | Code |
|---|---|---|
| [architecture.md](docs/architecture.md) | What runs where, why, and how fast | `server/src/proofs/hub/app.py`, `importer/app.py` |
| [storage.md](docs/storage.md) | NAS volumes and permissions, trash, backups, duplicates | `copyparty.py`, `hub/trash/` |
| [importing.md](docs/importing.md) | Analysis: faces, numbers, bursts, exposure, RAW previews | `analysis/`, `importer/pipeline.py` |
| [web.md](docs/web.md) | The web app: stack, theme, adding components | `web/src/` |
| [export.md](docs/export.md) | Google Photos and Instagram export | `hub/export/` |
| [security.md](docs/security.md) | Who can see what, alerts, canary | `hub/auth.py`, `hub/share/`, `hub/security/` |
| [deploy.md](docs/deploy.md) | Running the hub, exposing share links, backups, recovery | `Dockerfile` |
| [config.md](docs/config.md) | Every setting (generated) | `config.py` |
