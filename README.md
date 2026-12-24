# pics

Cull event photos, keep only the files worth keeping, and let the people in them find their own photos by selfie or jersey number.

- **Import**, on the computer with the photos: reads a memory card or any folder, finds faces, jersey numbers, bursts and bad exposure, and uploads the originals with verified checksums.
- **Cull**, in the browser: keyboard-driven review with bursts stacked. For each photo keep every file, only the JPEG, only the RAW, or nothing. Culled files go to a trash that empties itself after 14 days by default.
- **Share**: one link and QR code per event. Guests see only the photos you shared, search them by selfie or number, and download a watermarked, smaller copy.
- **Export**: the RAW, the camera JPEG as it is, or a reduced and watermarked copy, as one file or a zip.

pics has two parts. The **importer** runs where the photos are and does the heavy analysis. The **hub** is the web app and its database, and runs where it can stay on. The photos themselves live in [copyparty](https://github.com/9001/copyparty), a file server, under an account that can't delete them.

## Try it on one computer

You need [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh), exiftool (`brew install exiftool`, or `apt install libimage-exiftool-perl`) and a folder with a few JPEGs. Run everything from this folder.

1. Start copyparty in one terminal. It comes with the development dependencies, and [copyparty.example.conf](copyparty.example.conf) keeps its files in `data/`. Its warning about TLS certificates doesn't matter here.

   ```sh
   uv run --project server python -m copyparty -c copyparty.example.conf
   ```

2. In a second terminal, run `uv run --project server pics config`. It creates the settings file and prints where it is. Replace what is in it with:

   ```toml
   [copyparty]
   url = "http://127.0.0.1:3923"
   password = "change-me-pics"  # as in copyparty.example.conf

   [hub]
   password = "change-me-hub-login"  # 12 characters or more
   secret_key = "only-for-trying-pics-on-this-computer"

   [importer]
   hub_url = "http://127.0.0.1:8000"
   hub_password = "change-me-hub-login"  # the same as the hub's password
   ```

3. Start the hub with `uv run --project server pics hub`. The first start builds the web app and downloads the face model (about 280 MB); wait until the download is done, because the importer uses the same copy.
4. In a third terminal, run `uv run --project server pics importer`. It opens the import page: choose the folder, create an event and start.
5. Open `http://127.0.0.1:8000`, log in with the hub's password and open the event. `?` lists the keyboard shortcuts. To see what a guest sees, press `S` then `A` on a photo to share it, set the event to **Link only** with its gallery on under Share, and open its link.

If something can't connect, `uv run --project server pics check` shows where each importer setting comes from and whether the hub and copyparty accept it, without printing a password.

## Set it up for real

1. On your NAS or server, give copyparty the account and the two volumes in [docs/storage.md](docs/storage.md), and run the hub next to it in Docker: [docs/deploy.md](docs/deploy.md).
2. On the computer you import from, put the `[copyparty]` and `[importer]` tables in the settings file, with the server's addresses and your own passwords. Every setting is in [docs/config.md](docs/config.md).
3. Run `uv run --project server pics importer` there whenever you have photos to import.

## Develop

`./check` runs everything CI runs: the linter, the server tests (they start their own copyparty), and the web app's tests, type check and build. Tests that need exiftool or the face model are skipped without them; running `pics hub` once downloads the model.

`bun run dev` in `web/` serves the pages with live reload against a hub on this computer. After changing a setting or a route, run `uv run --project server pics gen`.

## Docs

| Doc | Covers | Code |
|---|---|---|
| [architecture.md](docs/architecture.md) | What runs where and why, where code lives, how to change things | `server/src/pics/` |
| [storage.md](docs/storage.md) | copyparty volumes and permissions, trash, duplicates, adding a storage backend | `storage/`, `hub/trash/` |
| [importing.md](docs/importing.md) | Analysis: faces, numbers, bursts, exposure, RAW previews | `analysis/`, `importer/` |
| [web.md](docs/web.md) | The web app: stack, theme, adding components, cull screen rules | `web/src/` |
| [export.md](docs/export.md) | What an export contains | `hub/export/` |
| [security.md](docs/security.md) | Who can see what, what a download carries, login, rate limits, alerts | `hub/auth.py`, `hub/ratelimit.py`, `hub/share/`, `hub/security/`, `hub/stats/` |
| [deploy.md](docs/deploy.md) | Running the hub, ports, backups, recovery | `Dockerfile`, `hub/backup.py` |
| [config.md](docs/config.md) | Every setting (generated) | `config.py` |

## License

pics is under the [MIT license](LICENSE).

The face recognition models (insightface `buffalo_l`) are licensed for non-commercial use only, so pics as it stands can't be used to sell photos. They are downloaded at first start and are not part of this repository.
