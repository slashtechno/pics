# Running the hub


## What it needs from copyparty


## Run it

```sh
docker build -t pics-hub .
docker run -d --name pics --restart unless-stopped --read-only --tmpfs /tmp \
  -p <tailnet-or-lan-ip>:8100:8000 -v /path/to/pics-data:/data --env-file pics.env pics-hub
```

`pics.env`, a Docker env file, holds `COPYPARTY_URL`, `COPYPARTY_PASSWORD`, `HUB_PASSWORD`, `HUB_SECRET_KEY` and `HUB_PUBLIC_URL`; see [config.md](config.md). The container runs as uid 10001, so that user must own the data folder.

### Tinyauth login (optional)

The hub can log the owner in through Tinyauth over OpenID Connect instead of the password. Register a client in Tinyauth for pics, with the owner app's callback as a trusted redirect URI, e.g. `http://nas.local:8100/api/auth/oidc/callback`. Then add all five OIDC variables to `pics.env`:

```sh
HUB_OIDC_ISSUER=https://auth.example.com
HUB_OIDC_CLIENT_ID=pics
HUB_OIDC_CLIENT_SECRET=...
HUB_OIDC_REDIRECT_URL=http://nas.local:8100/api/auth/oidc/callback
HUB_OIDC_USERS=you
```

`HUB_OIDC_USERS` lists the Tinyauth accounts that may log in (user names, separated by spaces); each is a full owner and every other Tinyauth account is refused. The five settings are all-or-nothing: a partial set stops the hub at start. The container must be able to reach `HUB_OIDC_ISSUER` for discovery and the token exchange, for example `docker exec pics wget -qO- "$HUB_OIDC_ISSUER/.well-known/openid-configuration"`. The password login and the importer's bearer token keep working, so a Tinyauth outage does not lock you out.

## Ports

The hub serves two apps ([security.md](security.md#exposure-two-ports-no-proxy-rules) says why).

- Owner access: the port you publish. `-p <tailnet-or-lan-ip>:8100:8000` reaches the whole app from your LAN and, at the Pi's tailnet address, from anywhere on your tailnet, with no `tailscale serve`. Publishing to that address keeps it off `0.0.0.0` (the whole home network).
- Public access: point a tunnel or Cloudflare at `http://pics:8001`, one hostname and one service. It serves only guest pages and the portfolio.

## Renaming a volume

Change `COPYPARTY_ROOT` and `COPYPARTY_TRASH_ROOT` and restart: the database stores paths relative to them, so nothing else needs fixing. If the hub can't list its photos volume, every owner page says so.

## Backups


`docker exec pics pics snapshot-db /data/backup/now.db` takes one on demand. `models/` can be skipped; it downloads again. Leave the trash volume out of backups, or emptying the trash frees nothing.

## Recovery

| Lost | Do |
|---|---|
| The database | Copy the newest `backups/pics-*.db` over `pics.db` (hub stopped). With no snapshot: mount the photos volume where the importer runs, set `nas_mount` under `[importer]` in the settings file (or `IMPORTER_NAS_MOUNT`), and run `pics reindex`. Everything comes back unshared and undecided, and the Settings page's values revert to the config: it stores only overrides. |
| Previews or face models | Nothing: models download again; previews come back with `pics reindex` after deleting the affected events. |
