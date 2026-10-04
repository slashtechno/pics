# Running the hub


## What it needs from copyparty


## Run it

```sh
docker build -t pics-hub .
docker run -d --name pics --restart unless-stopped --read-only --tmpfs /tmp \
  -p <tailnet-or-lan-ip>:8100:8000 -v /path/to/pics-data:/data --env-file pics.env pics-hub
```

`pics.env`, a Docker env file, holds `COPYPARTY_URL`, `COPYPARTY_PASSWORD`, `HUB_PASSWORD`, `HUB_SECRET_KEY` and `HUB_PUBLIC_URL`; see [config.md](config.md). The container runs as uid 10001, so that user must own the data folder. Owner pages are then at `http://<host>:8100` on your LAN or tailnet. Publish to a specific address (`-p <tailnet-or-lan-ip>:8100:8000`), not `0.0.0.0`: everyone on the home network can otherwise reach the login page.

## Exposing share links

Point a public hostname (for example a Cloudflare tunnel) at the hub, forwarding only these paths and
returning 404 for the rest: `^/(e/|api/discoverable|api/share/|_app/|favicon|robots\.txt)`. In
THE boundary for what strangers reach — the hub deliberately doesn't second-guess it (no
proxy-header sniffing); owner pages are password-gated wherever they're reachable. `api/discoverable`
belongs on the allowlist only when you have discoverable (portfolio) events.

## Backups


`docker exec pics pics snapshot-db /data/backup/now.db` takes one on demand. `models/` can be skipped; it downloads again. Leave the trash volume out of backups, or emptying the trash frees nothing.

## Recovery

| Lost | Do |
|---|---|
| The database | Copy the newest `backups/pics-*.db` over `pics.db` (hub stopped). With no snapshot: mount the photos volume where the importer runs, set `nas_mount` under `[importer]` in the settings file (or `IMPORTER_NAS_MOUNT`), and run `pics reindex`. Everything comes back unshared and undecided, and the Settings page's values revert to the config: it stores only overrides. |
| Previews or face models | Nothing: models download again; previews come back with `pics reindex` after deleting the affected events. |
