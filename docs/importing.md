# Importing and analysis

The source is any folder of photos: a memory card, or a copy already on your disk. Nothing in it is changed. Running a folder again is safe: files already imported are skipped by checksum, and unfinished uploads resume ([storage.md](storage.md#files-still-uploading)). Files you deleted from the trash are skipped too, and the import says how many; tick **Also import files I deleted before** to bring them back ([storage.md](storage.md#duplicates)).

Per photo, in `importer/pipeline.py` (the analysis itself is `analysis/photo.py`): pair RAW and JPEG by name, read metadata, hash, analyse a 1920 px working image, register with the hub (culling can start now), then upload. Uploads run three at a time alongside analysis.

An import is in one phase at a time (`Phase` in `importer/pipeline.py`): idle, then scanning, analyzing and uploading, ending in exactly one of stopped, done or failed. Only one runs at a time: a second start, even at the same instant, is refused. Stop is safe to press at any time, including just after the import ended. The import page reads the phase from the importer, so reloading it keeps showing progress; only restarting the importer forgets it, and running the folder again resumes.

| Signal | How | Where |
|---|---|---|
| Capture time, camera, in-camera stars | exiftool. Nikon and Canon write the star rating to `XMP:Rating`; it becomes the photo's starting rating. | `analysis/metadata.py` |
| Image | The camera JPEG, else the JPEG embedded in the RAW (no RAW decoding); the importer tells the hub which (`preview_source`) | `analysis/preview.py` |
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

## Adding photos by hand and measuring again

To add photos without the importer, drop them into the event's folder in copyparty (subfolders work), then run `uv run --project server pics reanalyze <event id or name>`. Run it where `pics importer` runs: it needs the face model and the importer settings, but not a mounted volume.

Every run first registers files in the event's folder the hub has no path for. They are analysed like an import and registered where they already are, so nothing is uploaded again. A file the hub already has by checksum, such as a copy of an imported photo, is not registered a second time; the command prints its path so you can delete it. By default that is all it does, so it stays quick.

To measure photos the hub already has, for example after changing a model or a threshold, add `--reimport` to also register files you deleted from the trash before, `--stem DSC_0001` (repeatable) for named photos or `--all` for the whole event. The picture is fetched from the NAS (the camera JPEG, else the JPEG embedded in the RAW), run through the same `analyze_photo` (`analysis/photo.py`) the importer uses, and faces, numbers, exposure, sharpness and previews are replaced through `PUT /api/ingest/photos/{id}/analysis`. Decisions, ratings, sharing, covers and files stay as they are. Capture time, camera and camera stars aren't measured from the picture, so they stay too. Photos with no file on the NAS (still uploading, trashed or purged) are skipped, new files that were deleted from the trash before are skipped and counted (`--reimport` registers them), a photo that fails doesn't stop the rest, and a `--stem` that names no photo is reported. `pics reindex` is for the other case: it creates events only for folders that aren't one yet.

## Models

insightface downloads `buffalo_l` (about 280 MB) on first use into the data folder. Its pretrained models are licensed for non-commercial use only, which fits a hobby; selling photos through this would need a different face model. RapidOCR's models ship inside its package.
