# Architecture

```mermaid
flowchart LR
  source[Folder of photos] --> importer
  subgraph Computer[Computer with the photos]
    importer[Importer<br/>analysis + upload]
  end
  subgraph Server[NAS or server]
    copyparty[(copyparty<br/>/photos, /photos-trash)]
    hub[Hub<br/>database, cull UI, share pages]
  end
  importer -- originals, verified --> copyparty
  importer -- analysis + previews --> hub
  hub -- read, move, empty trash --> copyparty
  you[You, LAN or tailnet] --> hub
  guests[Guests] -- tunnel,<br/>share pages only --> hub
```

| Piece | Does |
|---|---|
| Importer (`pics importer`) | Finds photos, analyses them, registers them with the hub, uploads the originals to copyparty |
| Hub (`pics hub`) | Database, cull UI, trash, public share pages, selfie matching |
| copyparty | Stores every photo, under an account that can't delete them ([storage.md](storage.md)) |
| Web app (`web/`) | One SvelteKit build that serves both the hub's pages and the import page |

## Why it's split this way

Analysis is heavy and a NAS is often slow, so it runs on the computer with the photos. Share pages must work while that computer sleeps, so the hub runs on the server.

The backend is one Python package because face recognition, OCR and RAW handling are Python libraries, and the hub needs the importer's face code (`analysis/`) to match selfies.

Analysis takes roughly 1 to 2 seconds a photo on an M4 MacBook Air (20 MP JPEGs), so 10 to 15 minutes for 500 photos. Most of it is the jersey-number pass, which runs once on the frame and once per face.

## The database is disposable

The folders in copyparty are the truth for which photos exist. The database adds caches (analysis, hashes) and access state (decisions, ratings, who sees what). If it is lost, `pics reindex` rebuilds events and analysis from the folders, and every photo comes back undecided and **unshared**: losing the database can make photos private, never public. For the same reason sharing is never inferred from folders.

Only a [snapshot](deploy.md#backups) keeps decisions, ratings, sharing, event links, [activity counts](security.md#activity-counts) and the hashes of purged photos, without which re-importing an old card brings its rejects back.

The Settings page stores only overrides of the config, so losing them goes back to the config. Secrets and alert addresses stay in the config, or a lost database would silence the security alerts.

## Where code lives

One folder per feature, with its routes, models and logic together. `hub/app.py` builds the owner app and the guest app and registers the routers.

| Folder | Job |
|---|---|
| `server/src/pics/analysis/` | Faces, jersey numbers, bursts, exposure, metadata, RAW previews; shared by the importer and the hub |
| `server/src/pics/importer/` | The import page's API, the per-photo pipeline, `pics reindex`, `pics reanalyze` |
| `server/src/pics/hub/` | The hub, one folder per feature |
| `server/src/pics/storage/` | Where photos are kept, behind one interface |
| `server/src/pics/cli.py` | The `pics` commands; `pics --help` lists them |
| `server/src/pics/config.py` | Every setting |
| `server/db/migrations/` | dbmate SQL, up and down |
| `web/src/lib/` | The web app, one folder per feature; shared UI in `components/` |

## Changing things

| To change | Do |
|---|---|
| A setting | Edit `config.py`, then run `uv run --project server pics gen`, which writes [config.md](config.md) |
| An API route | Put it on the right router in its feature folder, then run the same command, which writes `web/openapi/`; the web app's typed client is generated from that |
| The schema | Add a dbmate file with up and down, and change the SQLAlchemy model; a test checks that they agree |
| Where photos are stored | [Add a backend](storage.md#adding-a-backend) |
| A screen | [web.md](web.md#add-things) |
