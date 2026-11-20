"""`pics reanalyze`: pick up photos added to an event's folder by hand, and measure photos again.

Every run first registers files in the event's folder the hub has no path for (say, dropped into copyparty).
They are fetched, analysed with the importer's own pipeline and registered where they already are, with no
upload and no mounted volume, so this works with any storage backend. A file the hub knows by checksum is
not registered a second time, and neither is one that was purged from the trash earlier, unless `reimport` says to bring it back.

Then the photos asked for (`stems` or `everything`) are measured again: the picture is fetched, run through the
same `analyze_photo` the importer uses, and faces, numbers, exposure, sharpness and previews are replaced.
Decisions, ratings, sharing and the files themselves stay. Camera metadata (capture time, camera, camera stars)
isn't measured from the picture, so it isn't touched either.
"""

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pics.analysis.files import JPEG_EXTS, RAW_EXTS
from pics.analysis.metadata import read_metadata
from pics.analysis.photo import analyze_photo
from pics.analysis.preview import choose_source, encode_previews
from pics.hub.ingest.schemas import Analysis, FaceIn
from pics.importer.hub_client import HubClient
from pics.importer.pipeline import Status, run_import
from pics.storage import Storage


@dataclass
class Result:
    registered: int = 0  # new photos picked up from the folder
    done: int = 0  # known photos measured again
    errors: list[str] = field(default_factory=list)
    unregistered: list[str] = field(default_factory=list)  # new files the hub already has under another path
    previously_deleted: int = 0  # photos among those that were purged from the trash earlier: skipped, not duplicates
    unknown_stems: list[str] = field(default_factory=list)


def _is_photo(path: str, folder: str) -> bool:
    parts = path.removeprefix(folder).strip("/").split("/")
    if any(p.startswith((".", "_")) for p in parts):  # hidden files, and _incoming and friends
        return False
    return Path(parts[-1]).suffix.lower() in JPEG_EXTS | RAW_EXTS


def _register_new(
    event_id: int, folder: str, new: list[str], hub: HubClient, storage: Storage, models_dir: Path, reimport: bool
) -> Status:
    status = Status()
    with tempfile.TemporaryDirectory() as tmp:
        where: dict[Path, str] = {}
        for path in new:
            local = Path(tmp) / path.removeprefix(folder).strip("/")
            storage.download(storage.at(path), local)
            where[local] = path
        run_import(Path(tmp), event_id, hub, storage, models_dir, status, stored_path=where.get, reimport=reimport)
    return status


def reanalyze(
    event_id: int,
    hub: HubClient,
    storage: Storage,
    models_dir: Path,
    stems: set[str] | None = None,
    everything: bool = False,
    reimport: bool = False,
    say: Callable[[str], None] = print,
) -> Result:
    """`stems` names known photos (without the extension) to measure again; `everything` means all of them."""
    result = Result()
    folder = hub.event(event_id)["folder"]
    known = hub.present_files(event_id)  # taken before registering, so a new photo isn't also measured again
    known_paths = {f.path for photo in known for f in photo.files}
    found = (storage.relative(path) for path, _ in storage.walk(storage.at(folder)))
    new = [path for path in found if path not in known_paths and _is_photo(path, folder)]
    if new:
        say(f"{len(new)} files in {folder} the hub has no path for: fetching them to look")
        status = _register_new(event_id, folder, new, hub, storage, models_dir, reimport)
        result.registered, result.errors = status.analyzed, list(status.errors)
        result.previously_deleted = status.previously_deleted
        now = hub.present_files(event_id)
        stored = {f.path for photo in now for f in photo.files}
        result.unregistered = [path for path in new if path not in stored]
        result.unknown_stems = sorted((stems or set()) - {photo.stem for photo in now})
    else:
        result.unknown_stems = sorted((stems or set()) - {photo.stem for photo in known})

    for photo in known:
        if not everything and photo.stem not in (stems or ()):
            continue
        # The same choice the importer makes: the camera JPEG, else the RAW's embedded JPEG
        by_kind = {f.kind: f for f in photo.files}
        source = choose_source("jpeg" in by_kind, "raw" in by_kind)
        stored_file = by_kind["jpeg" if source == "camera_jpeg" else "raw"]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                local = Path(tmp) / stored_file.path.rsplit("/", 1)[1]
                storage.download(storage.at(stored_file.path), local)
                is_jpeg = source == "camera_jpeg"
                raw_meta = None if is_jpeg else read_metadata([local])[local]
                a = analyze_photo(local if is_jpeg else None, None if is_jpeg else local, raw_meta, models_dir)
            hub.replace_analysis(
                photo.photo_id,
                Analysis(
                    preview_source=a.source,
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
