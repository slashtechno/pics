"""Measure photos that are already imported again, e.g. after a better face or number model.

The picture is fetched from the NAS and run through the same `analyze_photo` the importer uses. Only what was
measured from the picture is replaced (faces, numbers, exposure, sharpness, previews); decisions, ratings,
sharing and the files themselves stay as they are. Camera metadata (capture time, camera, camera stars) is not
measured from the picture, so it is not touched either.
"""

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pics.analysis.metadata import read_metadata
from pics.analysis.photo import analyze_photo, encode_previews
from pics.hub.ingest.schemas import Analysis, FaceIn
from pics.importer.hub_client import HubClient
from pics.storage import Storage


@dataclass
class Result:
    done: int = 0
    skipped: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _fetch(storage: Storage, path: str, into: Path) -> Path:
    local = into / path.rsplit("/", 1)[1]
    with storage.stream(path) as chunks, local.open("wb") as f:
        for chunk in chunks:
            f.write(chunk)
    return local


def reanalyze(
    event_id: int,
    hub: HubClient,
    storage: Storage,
    models_dir: Path,
    stems: set[str] | None = None,
    say: Callable[[str], None] = print,
) -> Result:
    """`stems` limits it to those photos (names without the extension); None means every photo of the event."""
    result = Result()
    for photo in hub.present_files(event_id):
        if stems is not None and photo.stem not in stems:
            continue
        # The camera JPEG if there is one, else the RAW's embedded JPEG: the same choice the importer makes.
        jpeg = next((f for f in photo.files if f.kind == "jpeg"), None)
        stored = jpeg or photo.files[0]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                local = _fetch(storage, stored.path, Path(tmp))
                raw_meta = None if jpeg else read_metadata([local])[local]
                a = analyze_photo(local if jpeg else None, None if jpeg else local, raw_meta, models_dir)
            hub.replace_analysis(
                photo.photo_id,
                Analysis(
                    exposure=a.quality.exposure,
                    mean_luma=a.quality.mean_luma,
                    sharpness=a.quality.sharpness,
                    dhash=a.quality.dhash,
                    faces=[FaceIn.encode(f.box, f.score, f.embedding) for f in a.faces],
                    numbers=a.numbers,
                ),
                *encode_previews(a.image),
            )
        except Exception as e:  # one unreadable photo must not stop the rest of the event
            result.errors.append(f"{photo.stem}: {e}")
            continue
        result.done += 1
        say(f"{photo.stem}: {len(a.faces)} faces, numbers {', '.join(a.numbers) or 'none'}")
    return result
