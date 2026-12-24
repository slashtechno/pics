# Importing and analysis

The source is any folder: a memory card, or a copy on your disk. Nothing in it is changed. A RAW and a JPEG with the same name in the same folder are one photo; a second RAW or JPEG of that name becomes a photo of its own.

Importing a folder again is safe: files the hub knows are skipped by checksum, and unfinished uploads resume. Files you deleted from the trash are skipped too, unless you tick **Also import files I deleted before**.

## What is measured

Each photo is registered with the hub as soon as it is analysed, so culling can start while the uploads run.

| Signal | How | Where |
|---|---|---|
| Capture time, camera, in-camera stars | exiftool. The camera's stars (`XMP:Rating`) become the photo's starting rating. | `analysis/metadata.py` |
| Image | The camera JPEG, else the JPEG embedded in the RAW; RAWs are never decoded | `analysis/preview.py` |
| Faces | insightface `buffalo_l`: detection at two scales (320 for close-up selfies, 1024 for small faces in wide shots) and a 512-number identity embedding per face | `analysis/faces.py` |
| Jersey numbers | RapidOCR over the whole frame, plus a crop under each face, cut from the full-size photo and straightened when the head is tilted | `analysis/numbers.py` |
| Exposure | Share of crushed or blown pixels and mean brightness | `analysis/quality.py` |
| Sharpness | Variance of the Laplacian on the sharpest face, else the whole frame. Only compared within a burst. | `analysis/quality.py` |
| Bursts | Same camera, frames under 1.5 s apart, similar enough by perceptual hash. Computed when the cull view loads, never stored. | `analysis/bursts.py` |

Every threshold is a named constant at the top of its file.

## Jersey numbers: what to expect

Scored on four real game photos against numbers read by eye:

| Method | Found | Wrong |
|---|---|---|
| Whole frame only | 3 of 9 | 1 |
| Whole frame + face crops | 11 of 16 | 0 |
| Same, photos rotated 30° | about 11 of 16 | 1 to 2 |

Misses are numbers half-hidden by an arm, cut off by the frame edge, small (under about 40 px in the 1920 px working image) or dark. Players facing away have no face, so only the whole-frame pass can find them. A person detector would find more of them; it was left out to avoid another model to maintain.

RapidOCR misses white digits on some saturated colours given colour input, so it reads luma with stretched contrast. Jersey fonts are stylised, so a crop with one big number reads far better than a wide shot.

Rerun the score after changing OCR, from `server/`: `uv run python scripts/ocr_benchmark.py`. It reads photos named after their numbers (`72-53-75.JPG`) from `benchmark-photos/` in the repo root, which is gitignored.

## Commands for an event's folder

Both run where the importer runs, and need its settings. `<event>` is an id or an exact name. Neither touches decisions, ratings or sharing of photos the hub knows.

| Command | Use it when | Does |
|---|---|---|
| `pics reanalyze <event>` | You put photos into the event's folder in copyparty by hand | Registers the new files where they are. It prints the path of any copy of a photo the hub already has. |
| `pics reanalyze <event> --all`, or `--stem DSC_0001` (repeatable) | You changed a model or a threshold | Also measures known photos again: faces, numbers, exposure, sharpness and previews. |
| `pics reindex` | The database is lost ([deploy.md](deploy.md#recovery)) | Creates an event for each folder of the mounted volume and imports what is in it. |

`--reimport` makes `reanalyze` also register files that were deleted from the trash before.

## Models

insightface downloads `buffalo_l` on first use. Its license is non-commercial ([README](../README.md#face-model-license)); selling photos through pics would need a different face model. RapidOCR's models ship inside its package.
