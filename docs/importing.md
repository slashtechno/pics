# Importing and analysis

Per photo, in `importer/pipeline.py`: pair RAW and JPEG by name, read metadata, hash, analyse a 1920 px working image, register with the hub (culling can start now), then upload. Uploads run three at a time alongside analysis.

| Signal | How | Where |
|---|---|---|
| Capture time, camera, in-camera stars | exiftool. Nikon and Canon write the star rating to `XMP:Rating`; it becomes the photo's starting rating. | `analysis/metadata.py` |
| Image | The camera JPEG, else the JPEG embedded in the RAW (no RAW decoding) | `analysis/preview.py` |
| Faces | insightface `buffalo_l`: detection at two scales (320 for close-up selfies, 1024 for small faces in wide shots) and a 512-number identity embedding per face | `analysis/faces.py` |
| Jersey numbers | RapidOCR over the whole frame, plus a crop under each face, cut from the full-resolution photo and straightened when the head is tilted | `analysis/numbers.py` |
| Exposure | Share of crushed or blown pixels and mean brightness | `analysis/quality.py` |
| Sharpness | Variance of the Laplacian on the sharpest face, else the whole frame. Only compared within a burst. | `analysis/quality.py` |
| Bursts | Same camera, frames under 1.5 s apart, similar enough by perceptual hash. Computed when the cull view loads, never stored. | `analysis/bursts.py` |

Every threshold is a named constant at the top of its file.

## Jersey numbers: what to expect

Scored on four real game photos (`benchmark-photos/`, gitignored), against numbers read by eye:

| Method | Found | Wrong |
|---|---|---|
| Whole frame only | 3 of 9 | 1 |
| Whole frame + face crops | 11 of 16 | 0 |
| Same, photos rotated 30° | about 11 of 16 | 1 to 2 |

Misses are numbers half-hidden by a glove or arm, cut off by the frame edge, or small and dark: two numbers in the night shot flip between found and missed with tiny resizing differences. Numbers smaller than about 40 px in the working image are missed everywhere. Players facing away have no face, so only the whole-frame pass can find them. Rerun the score after changing OCR: `uv run python scripts/ocr_benchmark.py` from `server/`, with photos named after their numbers (`72-53-75.JPG`).

RapidOCR's detector missed white digits on some saturated colours given colour input, so it reads luma with stretched contrast. Jersey fonts are stylised, so a crop with one big number reads far better than a wide shot. A person detector would also find people facing away; it was left out to avoid another model to maintain.

## Measuring photos again

`uv run --project server pics reanalyze <event id or name> [--stem DSC_0001 ...]` measures an event's stored photos again, for example after changing a model or a threshold. Run it where `pics importer` runs (it needs the face model and the importer settings).

For each photo it fetches the picture from the NAS (the camera JPEG, else the JPEG embedded in the RAW), runs the same `analyze_photo` (`analysis/photo.py`) the importer uses, and replaces faces, numbers, exposure, sharpness and previews through `PUT /api/ingest/photos/{id}/analysis`. Decisions, ratings, sharing, covers and files stay as they are. Capture time, camera and camera stars aren't measured from the picture, so they stay too. Photos with no file on the NAS (still uploading, trashed or purged) are skipped, and a photo that fails doesn't stop the rest.

## Files you add to the NAS by hand

The hub only knows photos the importer registered, so a file dropped straight into copyparty stays invisible. To add it, set `nas_mount` to where the photos volume is mounted, then import the event's own folder on the import page and choose that event. Files the hub already has are skipped by checksum; each new one is analysed and registered where it already is, not uploaded again. `pics reindex` is for the other case: it creates events only for folders that aren't one yet.

## Models

insightface downloads `buffalo_l` (about 280 MB) on first use into the data folder. Its pretrained models are licensed for non-commercial use only, which fits a hobby; selling photos through this would need a different face model. RapidOCR's models ship inside its package.
