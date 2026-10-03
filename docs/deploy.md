# Running the hub

The hub is meant to run always-on next to copyparty (on the NAS), so share links work while your Mac sleeps. Nothing deploys it automatically yet; this is what it needs.

## What it needs from copyparty


## Run it

```sh
docker build -t proofs-hub .
docker run -d --name proofs --restart unless-stopped --read-only --tmpfs /tmp \
  -p 8100:8000 -v /path/to/proofs-data:/data --env-file proofs.env proofs-hub
```

`proofs.env` holds `COPYPARTY_URL`, `COPYPARTY_PASSWORD`, `HUB_PASSWORD`, `HUB_SECRET_KEY` and `HUB_PUBLIC_URL`; see [config.md](config.md). The container runs as uid 10001, so that user must own the data folder. Owner pages are then at `http://<host>:8100` on your LAN or tailnet.

## Exposing share links

Point a public hostname (for example a Cloudflare tunnel) at the hub, forwarding only these paths and returning 404 for the rest: `^/(e/|api/share/|_app/|favicon|robots\.txt)`. The hub refuses owner pages through any proxy on its own too; see [security.md](security.md).

## Backups

Back up the data folder, but not the live `proofs.db` (a copy taken while it's written can be corrupt): snapshot it first with `docker exec proofs proofs snapshot-db /data/backup/proofs.db` and back up that file. `models/` can be skipped; it downloads again. Leave the trash volume out of backups, or emptying the trash frees nothing.

## Recovery

| Lost | Do |
|---|---|
| The database | Restore the latest snapshot as `proofs.db`. With no snapshot: mount the photos volume where the importer runs, set `IMPORTER_NAS_MOUNT`, and run `proofs reindex`. Everything comes back unshared and undecided. |
| Previews or face models | Nothing: models download again; previews come back with `proofs reindex` after deleting the affected events. |
