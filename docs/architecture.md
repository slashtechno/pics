# Architecture

```mermaid
flowchart LR
  source[Folder of photos] --> importer
  subgraph Mac
    importer[Importer<br/>analysis + upload]
  end
  subgraph NAS[NAS, Raspberry Pi]
    copyparty[(copyparty<br/>/photos, /photos-trash)]
    hub[Hub<br/>DB, cull UI, share pages]
  end
  importer -- originals, verified --> copyparty
  importer -- analysis + previews --> hub
  hub -- read, move, empty trash --> copyparty
  you[You, LAN or tailnet] --> hub
  guests[Guests] -- Cloudflare tunnel,<br/>share pages only --> hub
```

| Piece | Runs on | Does |
|---|---|---|
| Importer (`pics importer`) | The machine with the photos (a card reader or any folder on that machine) | Finds photos, analyses them, registers them with the hub, uploads originals to copyparty |
| Hub (`pics hub`) | The NAS, in Docker ([deploy.md](deploy.md)) | Database, cull UI, apply/trash, public share pages, selfie matching |
| copyparty | The NAS | Stores every photo; the hub and importer use a service account that can't delete photos |
| Web app (`web/`) | Browser | One SvelteKit build serves both the hub's pages and the import page |

## Why it's split this way

Analysis is heavy and the Pi is slow, so it runs on the Mac while reading the photos. Share pages must be up when the Mac sleeps, so the hub lives on the NAS. Both halves share `server/src/pics/analysis/`.

The backend is one Python package (FastAPI) because face recognition, OCR and RAW handling are Python libraries, and the hub needs the importer's face code to match selfies. The web app's client is generated from the hub's OpenAPI schema (`web/openapi/`).

## The database is disposable

The NAS folders are the truth for which photos exist. The database adds caches (analysis, previews, hashes) and access state (decisions, ratings, who sees what). If it's lost, `pics reindex` rebuilds events and analysis from the folders, and every photo comes back undecided and **unshared**: losing the database can make photos private, never public. Two things can't be rebuilt, so only the snapshot keeps them: activity counts ([security.md](security.md#activity-counts)) and the hashes of purged photos (`purged_files`), without which re-importing an old card brings its rejects back. The hub snapshots the database daily ([deploy.md](deploy.md#backups)), which keeps decisions and sharing. Sharing is never inferred from folders, so moving a folder can't publish anything.

The Settings page's values (profile links, artist, trash/snapshot days) are deliberately shaped to survive this too: the `runtime_settings` table stores only overrides of the deploy-time config, every column nullable, so a restore that loses the row reverts to the config rather than losing a setting. Nothing secret goes in the database on purpose — alert webhooks and the watermark file stay deploy-time, or a lost database would silence security alerts. The page's "Use the config again" button deletes that row.

## How fast

Measured on an M4 MacBook Air, per photo (20 MP Nikon JPEG):

| Step | Time |
|---|---|
| Decode to the 1920 px working image | 0.16 s |
| Faces (detect + embed) | 0.15 s |
| Jersey numbers (whole frame + one crop per face) | 0.3 s + 0.3 s per face |
| Everything else (metadata, exposure, hashes, previews) | 0.2 s |

So roughly 1 to 2 s a photo, or 10 to 15 minutes for a 500-photo day. Upload runs alongside; its speed isn't measured. copyparty's own web uploader reaches about 47 MB/s over the direct cable and about 4 MB/s on wifi, and the importer sends three whole files at a time, so expect somewhat less.

A Raspberry Pi would be roughly 6 to 10 times slower than the M4 at analysis (an estimate, not measured), which is why the NAS doesn't do it. Moving imports to a faster server needs no code change: run `pics importer` there.

## Where code lives

One folder per feature, with its routes, models and logic together. Removing a feature means deleting its folder and one registration line in `hub/app.py`.

| Folder | Job |
|---|---|
| `server/src/pics/analysis/` | Faces, jersey numbers, bursts, exposure, metadata, RAW previews. Shared by the importer and the hub (selfie search). |
| `server/src/pics/hub/stats/` | Anonymous activity counters: `log.py` writes them (one call per thing counted), `visitor.py` and `geo.py` turn a visit into coarse labels, `routes.py` is the owner's Activity data. |
| `server/src/pics/importer/` | The importer app, the per-photo pipeline, `pics reindex`. |
| `server/src/pics/storage/` | Where photos are kept, behind one interface ([storage.md](storage.md)). Nothing else talks to a backend. |
| `server/src/pics/hub/` | The hub: `app.py` builds the owner app and the guest app; one folder per feature below it (`events`, `photos`, `ingest`, `trash`, `export`, `share`, `security`, `stats`, `settings`), plus `auth.py`, `ratelimit.py`, `backup.py`, `db.py`, `deps.py`, `previews.py`. |
| `server/src/pics/cli.py` | The `pics` commands: one function per command, declared in one table. |
| `server/src/pics/config.py` | Every setting, read from the file and the environment ([config.md](config.md) is generated from it). |
| `server/db/migrations/` | dbmate SQL, up and down. |
| `web/src/lib/` | One folder per feature (`cull`, `events`, `export`, `share`, `importer`, `security`, `settings`, `auth`); shared UI in `components/` ([web.md](web.md)). |

## Changing things

| To change | Do |
|---|---|
| A setting | Edit `config.py`, then `uv run pics gen` (regenerates [config.md](config.md)) |
| An API route | Put it on the right router in its feature folder, then `uv run pics gen` (regenerates `web/openapi/`); a test fails if you forget |
| The schema | A new dbmate file in `server/db/migrations/` with up and down, plus the SQLAlchemy model; `test_migrations_match_the_models` checks they agree. The `events.share_token` column holds the event's address; SQLite can't rename it in place |
| Where photos are stored | A new backend: [storage.md](storage.md#adding-a-backend) |
| A screen | [web.md](web.md#add-things) |

The hub keeps its database connection pool as large as the thread pool that serves requests (anyio's 40), so a request never waits on a connection; SQLite connections are cheap. Run the whole test suite with `uv run --project server pytest`.
