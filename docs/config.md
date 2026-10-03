<!-- Generated from server/src/proofs/config.py by `uv run proofs gen`. Edit that file, not this one. -->
# Configuration

Set these as environment variables, or as `NAME=value` lines in `proofs.env` in your user config folder (`uv run proofs --help` prints where that is). Settings marked required have no default.

## Copyparty

| Variable | Default | Meaning |
|---|---|---|
| `COPYPARTY_URL` | required | Copyparty base URL, e.g. `http://copyparty:3923` on the NAS's Docker network or the LAN address from a Mac. |
| `COPYPARTY_PASSWORD` | required | Password of the `photos` service account (rwm, no delete). |
| `COPYPARTY_ROOT` | `/photos` | Copyparty volume the service account owns. Event folders and `_trash/` live inside it. |

## Hub

| Variable | Default | Meaning |
|---|---|---|
| `HUB_PASSWORD` | required | Owner login for the cull UI. The importer also sends it as a bearer token. At least 12 characters. |
| `HUB_SECRET_KEY` | required | Signs session cookies and photo links. `openssl rand -base64 48`; changing it logs you out. |
| `HUB_DATA_DIR` | user data folder | SQLite database, previews and face models. Back this up. |
| `HUB_PUBLIC_URL` | `http://localhost:8000` | Base URL strangers use, for share links and QR codes. |
| `HUB_HOST` | `127.0.0.1` | Interface to bind. `0.0.0.0` inside Docker. |
| `HUB_PORT` | `8000` | Port to bind. |
| `HUB_WATERMARK_TEXT` | `` | Text stamped on public downloads when an event has watermarking on, e.g. your Instagram handle. |
| `HUB_ARTIST` | `` | Written to the EXIF Artist/Copyright tags of public downloads. |
| `HUB_ALERT_URLS` | `` | Where security alerts go: one or more [Apprise URLs](https://github.com/caronc/apprise/wiki), separated by spaces, e.g. `discord://id/token mailto://user:pass@gmail.com`. Empty: alerts only appear on the Security page. |
| `HUB_OWNER_OVER_INTERNET` | `False` | Allow the owner login and cull UI through the Cloudflare tunnel or any proxy. Off: owner pages work only on your LAN or tailnet, and the internet sees only share pages. |

## Importer

| Variable | Default | Meaning |
|---|---|---|
| `IMPORTER_HUB_URL` | required | Where the hub runs, e.g. `http://nas.local:8000`. |
| `IMPORTER_HUB_PASSWORD` | required | Same value as the hub's HUB_PASSWORD. |
| `IMPORTER_NAS_MOUNT` | `None` | Local path where the copyparty photos volume is mounted, if any. Folders inside it are indexed in place instead of uploaded. |
| `IMPORTER_PORT` | `5180` | Port for the import page. Always binds to localhost. |
