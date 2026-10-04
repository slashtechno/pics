# Running the hub


## What it needs from copyparty


## Run it

```sh
docker build -t pics-hub .
docker run -d --name pics --restart unless-stopped --read-only --tmpfs /tmp \
  -p <tailnet-or-lan-ip>:8100:8000 -v /path/to/pics-data:/data --env-file pics.env pics-hub
```

`pics.env`, a Docker env file, holds `COPYPARTY_URL`, `COPYPARTY_PASSWORD`, `HUB_PASSWORD`, `HUB_SECRET_KEY` and `HUB_PUBLIC_URL`; see [config.md](config.md). The container runs as uid 10001, so that user must own the data folder.

## Two ports, that's the whole exposure model

The hub serves two apps: `HUB_PORT` (8000) is everything — cull UI, settings, the lot — and
`HUB_PUBLIC_PORT` (8001) is the *guest surface*: share pages and the portfolio, with no owner or
login route compiled into it at all.

- **Owner access**: the port you publish. `-p <tailnet-or-lan-ip>:8100:8000` reaches the whole app
  from your LAN and, at the Pi's tailnet address, from anywhere on your tailnet — no `tailscale
  serve` needed. Publishing only to that address keeps it off `0.0.0.0` (the whole home network).
- **Public access**: point a tunnel/Cloudflare at `http://pics:8001`. That is the entire config —
  one hostname, one service, **no path rules**. A stranger reaching it can only ever see guest
  pages, because nothing else is mounted there. The portfolio listing lives on the same surface.

## Backups


`docker exec pics pics snapshot-db /data/backup/now.db` takes one on demand. `models/` can be skipped; it downloads again. Leave the trash volume out of backups, or emptying the trash frees nothing.

## Recovery

| Lost | Do |
|---|---|
| The database | Copy the newest `backups/pics-*.db` over `pics.db` (hub stopped). With no snapshot: mount the photos volume where the importer runs, set `nas_mount` under `[importer]` in the settings file (or `IMPORTER_NAS_MOUNT`), and run `pics reindex`. Everything comes back unshared and undecided, and the Settings page's values revert to the config: it stores only overrides. |
| Previews or face models | Nothing: models download again; previews come back with `pics reindex` after deleting the affected events. |
