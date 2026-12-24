# Running the hub

Run the hub on a machine that stays on, next to copyparty, so share links always work. First set up copyparty's account and volumes: [storage.md](storage.md).

## Run it

The hub and copyparty find each other by container name, which needs a shared Docker network:

```sh
docker network create pics
docker network connect pics copyparty   # your copyparty container's name
docker build -t pics-hub .
docker run -d --name pics --network pics --restart unless-stopped --read-only --tmpfs /tmp \
  -p <lan-or-tailnet-ip>:8100:8000 -v /path/to/pics-data:/data --env-file pics.env pics-hub
```

The container runs as uid 10001, which must own the data folder: `sudo chown 10001 /path/to/pics-data`.

`pics.env` holds the settings, all described in [config.md](config.md). These are the ones to start with:

```sh
COPYPARTY_URL=http://copyparty:3923
COPYPARTY_PASSWORD=...
HUB_PASSWORD=...
HUB_SECRET_KEY=...
HUB_PUBLIC_URL=https://photos.example.com
```

## Ports

The hub serves two apps; [security.md](security.md#two-ports) says what each one can reach.

- **8000, for you.** The command above publishes it on one address. Without an address, Docker publishes it on every network the machine is on.
- **8001, for guests.** Don't publish it. Attach your tunnel's container to the `pics` network and point it at `http://pics:8001`; `HUB_PUBLIC_URL` is the tunnel's address.

## Single sign-on (optional)

You can log in through any OpenID Connect provider whose ID token carries `preferred_username`, for example [Tinyauth](https://tinyauth.app). Register a client there with the redirect address `http://nas.local:8100/api/auth/oidc/callback`, using the address you open the hub on, then add to `pics.env`:

```sh
HUB_OIDC_ISSUER=https://auth.example.com
HUB_OIDC_CLIENT_ID=pics
HUB_OIDC_CLIENT_SECRET=...
HUB_OIDC_USERS=you
```

Set all four or none: the hub refuses to start with some of them. The container must be able to reach the issuer. The password keeps working, so an outage of the provider doesn't lock you out.

## Moving or renaming a volume

Change `COPYPARTY_ROOT` and `COPYPARTY_TRASH_ROOT` and restart. The database stores paths relative to them, so nothing else changes. If the hub can't list its photos volume, every owner page says so.

## Backups

pics doesn't back up your photos: include the photos volume in your own backups. Leave the trash volume out, or emptying the trash frees nothing there.

The hub writes a checked copy of its database to `backups/pics-<date>.db` in the data folder once a day and keeps the newest `HUB_BACKUPS_KEEP`. They sit on the same disk as the database, so include the data folder in your own backups too; `models/` can be left out. Don't rely on a copy of the live `pics.db`: recent changes sit in `pics.db-wal`.

`docker exec pics pics snapshot-db /data/backups/now.db` makes one on demand.

## Recovery

| Lost | Do |
|---|---|
| The database | Stop the hub. Delete `pics.db`, `pics.db-wal` and `pics.db-shm`, copy the newest `backups/pics-*.db` to `pics.db`, and start it. |
| The database and every snapshot | Start the hub, which makes an empty database. Where the importer runs, mount the photos volume, set `nas_mount` under `[importer]`, and run `uv run --project server pics reindex`. [What comes back](architecture.md#the-database-is-disposable). |
| Previews or face models | Restart the hub. It makes missing previews again from the photos, about two a second at most, and downloads the models. |
