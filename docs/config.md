<!-- Generated from server/src/pics/config.py by `uv run pics gen`. Edit that file, not this one. -->
# Configuration

Set these in `config.toml` in your user's settings folder for apps, or as environment variables, which win over the file and are how the Docker image is configured. `uv run pics config` creates the file with permissions that keep other users out (it holds passwords) and prints where it is. In the file, each section below is a table, and a key is the variable name without its prefix, lowercase: `COPYPARTY_URL` is `url` under `[copyparty]`. Settings marked required have no default.

```toml
[copyparty]
url = "http://nas.local:3923"
password = "..."  # the copyparty `photos` account

[importer]
hub_url = "http://nas.local:8100"
hub_password = "..."  # the hub's own login, not the copyparty one
```

## Copyparty

| Variable | Default | Meaning |
|---|---|---|
| `COPYPARTY_URL` | required | Copyparty base URL. Several, separated by spaces, are tried in order and the first that answers is used, e.g. `http://10.0.0.2:3923 http://nas.local:3923` (direct cable first, then LAN). On the NAS: `http://copyparty:3923`. |
| `COPYPARTY_PASSWORD` | required | Password of the copyparty account pics uses (rwm on the photos volume, no delete). |
| `COPYPARTY_ROOT` | `/photos` | Copyparty volume with the photos. The service account has rwm here: no delete. |
| `COPYPARTY_TRASH_ROOT` | `/photos-trash` | Separate copyparty volume for culled files. The only place the service account may delete (rwmd). |

## Hub

| Variable | Default | Meaning |
|---|---|---|
| `HUB_PASSWORD` | required | Owner password for the cull UI; the importer also sends it as a bearer token. At least 12 characters. |
| `HUB_SECRET_KEY` | required | Signs session cookies and photo links. `openssl rand -base64 48`; changing it logs you out. |
| `HUB_OIDC_ISSUER` | `None` | Tinyauth's base URL, e.g. `https://auth.example.com`. Set the four oidc settings (the redirect URL is optional) or none. |
| `HUB_OIDC_CLIENT_ID` | `None` | OIDC client id declared in Tinyauth, e.g. `pics`. |
| `HUB_OIDC_CLIENT_SECRET` | `None` | The client's secret from Tinyauth. |
| `HUB_OIDC_REDIRECT_URL` | `None` | Browser-visible callback `<owner app URL>/api/auth/oidc/callback`, when it must be one fixed address. Left empty, it is built from the address the browser opened the app on (https when a proxy sends X-Forwarded-Proto: https), so each address needs registering in Tinyauth. |
| `HUB_OIDC_USERS` | `None` | The Tinyauth accounts allowed to log in, each an email or preferred username, separated by spaces. Each is a full owner. Other Tinyauth accounts are refused. |
| `HUB_DATA_DIR` | user data folder | SQLite database, previews and face models. Back this up. |
| `HUB_PUBLIC_URL` | `http://localhost:8000` | Base URL strangers use, for share links and QR codes. |
| `HUB_HOST` | `127.0.0.1` | Interface to bind. `0.0.0.0` inside Docker. |
| `HUB_PORT` | `8000` | Port for the owner app: everything, password- or Tinyauth-gated. LAN/tailnet. |
| `HUB_PUBLIC_PORT` | `8001` | Port for the guest surface: share pages and the portfolio only — no owner routes exist there. Point a tunnel/Cloudflare at this one; it needs no path allowlist. |
| `HUB_WEBSITE` | `` | Your website, e.g. `example.com`. Watermarked on downloads as `example.com` and linked from the home page. |
| `HUB_INSTAGRAM` | `` | Your Instagram handle, e.g. `@you` or `instagram.com/you`. Watermarked as `@you` and linked from the home page. |
| `HUB_ARTIST` | `` | Written to the EXIF Artist/Copyright tags of public downloads. |
| `HUB_TRASH_DAYS` | `14` | Days culled files stay restorable in the trash before they're deleted for good. 0: only when you press Empty trash. |
| `HUB_BACKUPS_KEEP` | `7` | Daily database snapshots kept in `<data dir>/backups`. 0: no automatic snapshots. |
| `HUB_ALERT_URLS` | `` | Where security alerts go: one or more [Apprise URLs](https://github.com/caronc/apprise/wiki), separated by spaces, e.g. `discord://id/token mailto://user:pass@gmail.com`. Empty: alerts only appear on the Security page. |

## Importer

| Variable | Default | Meaning |
|---|---|---|
| `IMPORTER_HUB_URL` | required | Where the hub runs, e.g. `http://nas.local:8000`. Several, separated by spaces, are tried in order like COPYPARTY_URL. |
| `IMPORTER_HUB_PASSWORD` | required | Same value as the hub's HUB_PASSWORD. |
| `IMPORTER_NAS_MOUNT` | `None` | Local path where the copyparty photos volume is mounted, if any. Folders inside it are indexed in place instead of uploaded. |
| `IMPORTER_PORT` | `5180` | Port for the import page. Always binds to localhost. |
