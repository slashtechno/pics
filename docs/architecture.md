# Architecture

```mermaid
flowchart LR
  card[Memory card] --> importer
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
| Importer (`proofs importer`) | The machine with the memory card | Finds photos, analyses them, registers them with the hub, uploads originals to copyparty |
| Hub (`proofs hub`) | The NAS, in Docker (not deployed yet; [deploy.md](deploy.md)) | Database, cull UI, apply/trash, public share pages, selfie matching |
| copyparty | The NAS | Stores every photo; the hub and importer use a service account that can't delete photos |
| Web app (`web/`) | Browser | One SvelteKit build serves both the hub's pages and the import page |

## Why it's split this way

Analysis is heavy and the Pi is slow, so it runs where the files already are: the Mac, while reading the card. The share pages must be up when the Mac is asleep, so the hub lives on the NAS. Both halves run the same analysis code (`server/src/proofs/analysis/`), so a faster server can later do imports too: run the importer there and point it at a folder.

The backend is one Python package (FastAPI) rather than a TypeScript API plus a Python worker, because face recognition, OCR and RAW handling are Python libraries and the hub needs the same face code as the importer to match selfies. The web app gets a typed client generated from the hub's OpenAPI schema (`web/openapi/`).

## The database is disposable

The NAS folders are the truth for which photos exist. The database adds caches (analysis, previews, hashes) and access state (decisions, ratings, who sees what). If it's lost, `proofs reindex` rebuilds events and analysis from the folders, and every photo comes back undecided and **unshared**: losing the database can make photos private, never public. Database snapshots ([deploy.md](deploy.md#backups)) keep decisions and sharing too. Sharing is never inferred from folders, so moving a folder can't publish anything.

## How fast

Measured on an M4 MacBook Air, per photo (20 MP Nikon JPEG):

| Step | Time |
|---|---|
| Decode to the 1920 px working image | 0.16 s |
| Faces (detect + embed) | 0.15 s |
| Jersey numbers (whole frame + one crop per face) | 0.3 s + 0.3 s per face |
| Everything else (metadata, exposure, hashes, previews) | 0.2 s |

So roughly 1 to 2 s a photo, or 10 to 15 minutes for a 500-photo day. Upload runs alongside. Its speed isn't measured yet; as an estimate, copyparty's own uploader reaches about 47 MB/s over the direct cable (about 3.5 minutes for 10 GB) and wifi measured about 4 MB/s (about 40 minutes). The importer sends three whole files at a time rather than copyparty's parallel chunks, so it may be somewhat slower.

<details>
<summary>Would a Raspberry Pi 5 (or a faster server) help?</summary>

Only if the NAS does the analysis, which it doesn't by default. Estimates, not measurements: ONNX models on a Pi 4's Cortex-A72 run roughly 6 to 10 times slower than on an M4, so 10 to 20 s a photo (2 to 3 hours for 500). A Pi 5 is about 2 to 3 times faster than a Pi 4, so 40 to 90 minutes. A selfie search embeds one face, about 1 to 2 s on a Pi 4. A Pi 5 also helps uploads over Tailscale, where the Pi 4's CPU limits WireGuard throughput. Moving imports to a faster server needs no code change: run `proofs importer` there.

</details>

## Code map

`server/src/proofs/` is organised by feature: `analysis/` (shared by both halves), `importer/`, and `hub/<feature>/` with each feature's models, routes and logic together (`events`, `photos`, `ingest`, `trash`, `share`, `security`). `copyparty.py` is the only code that touches the NAS. Schema changes go in `server/db/migrations/` (dbmate, plain SQL, up and down).
