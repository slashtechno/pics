"""One import: find photos in a folder, analyse them here, register them with the hub, upload.

Analysis registers each photo as soon as it's done, so culling can start while the much slower
upload is still running. See docs/importing.md.
"""

import hashlib
import logging
import queue
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from pics.analysis.files import PhotoPair, find_pairs
from pics.analysis.metadata import Metadata, read_metadata
from pics.analysis.photo import PhotoAnalysis, analyze_photo
from pics.analysis.preview import encode_previews
from pics.hub.ingest.schemas import Analysis, FaceIn, FileIn, KnownFile, PhotoIn
from pics.importer.hub_client import AlreadyImported, HubClient, HubError
from pics.storage import Storage, StorageError, join
from pics.storage.base import INCOMING

log = logging.getLogger("pics.importer")  # the terminal shows the whole traceback, the page the one-line reason
_status_lock = threading.Lock()
UPLOAD_WORKERS = 3  # parallel uploads; one stream rarely fills a fast link like the direct cable
UPLOAD_ATTEMPTS = 3  # a flaky wifi or NAS hiccup usually clears within a few seconds
RETRY_PAUSE_SECONDS = 5  # multiplied by the attempt number: 5 s, then 10 s


class Phase(StrEnum):
    """An import goes idle, then scanning, analyzing and uploading in that order, and ends in exactly one of
    stopped, done or failed. A new import replaces the whole `Status`, so the ended phases never go back to idle."""

    idle = "idle"
    scanning = "scanning"
    analyzing = "analyzing"
    uploading = "uploading"
    stopped = "stopped"
    done = "done"
    failed = "failed"


RUNNING = frozenset({Phase.scanning, Phase.analyzing, Phase.uploading})


@dataclass
class Status:
    phase: Phase = Phase.idle
    event_id: int | None = None
    total: int = 0
    skipped: int = 0  # already imported, in this or another event
    previously_deleted: int = 0  # of those, photos whose files were purged from the trash earlier (skipped unless `reimport`)
    decisions_reset: int = 0  # photos brought back with a file their "keep only the other kind" decision had dropped: undecided again
    analyzed: int = 0  # registered with the hub. total = analyzed + skipped + failed once every photo was looked at
    failed: int = 0  # photos not imported because of an error; an upload that fails later only shows in `errors`
    to_upload: int = 0
    uploaded: int = 0
    errors: list[str] = field(default_factory=list)
    aborted: bool = False  # the import page asked to stop; analyzed/uploaded work stays as it stands

    @property
    def running(self) -> bool:
        return self.phase in RUNNING


@dataclass
class _Job:
    """What every photo of one import shares."""

    hub: HubClient
    storage: Storage
    stored_path: Callable[[Path], str | None]  # where a local file already sits in storage, if it does
    models_dir: Path
    uploads: "queue.Queue[_Upload | None]"
    status: Status
    reimport: bool = False  # bring back files that were purged from the trash, instead of skipping them


@dataclass
class _Upload:
    file_id: int
    local: Path
    checksum: str  # in the storage backend's format, from `Storage.new_checksum`
    dest_dir: str = ""  # NAS folder this file lands in: the event folder, maybe under a sub-folder
    resumed: bool = False  # an earlier run may have stored it without telling the hub


def hash_file(path: Path, storage: Storage) -> tuple[str, str]:
    """sha256 (our duplicate check) and the storage backend's own checksum (upload verification), in one read."""
    h256, stored = hashlib.sha256(), storage.new_checksum()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h256.update(chunk)
            stored.update(chunk)
    return h256.hexdigest(), stored.hexdigest()


def _hash_pairs(pairs: list[PhotoPair], storage: Storage, status: Status) -> dict[Path, tuple[str, str]]:
    """Hashes by file. A pair with a file that can't be read (a bad sector on the card) is an error and left out."""
    hashes: dict[Path, tuple[str, str]] = {}
    for pair in pairs:
        if status.aborted:
            break
        try:
            hashes |= {p: hash_file(p, storage) for _, p in pair.files}
        except OSError as e:
            status.errors.append(f"{pair.stem}: {e}")
            status.failed += 1
    return hashes


@contextmanager
def _upload_workers(job: _Job) -> Iterator[None]:
    """Threads that upload what the body enqueues. Leaving waits until the queue is done; on an error, or Ctrl-C, only
    for the files being uploaded now: the rest stays pending for the next run."""
    workers = [
        threading.Thread(target=_upload_worker, args=(job.uploads, job.hub, job.storage, job.status))
        for _ in range(UPLOAD_WORKERS)
    ]
    for t in workers:
        t.start()
    try:
        yield
    except BaseException:
        job.status.aborted = True
        raise
    finally:
        for _ in workers:
            job.uploads.put(None)  # one stop signal per worker
        for t in workers:
            t.join()


def run_import(
    folder: Path,
    event_id: int,
    hub: HubClient,
    storage: Storage,
    models_dir: Path,
    status: Status,
    subfolder: str = "",
    mirror: bool = False,
    stored_path: Callable[[Path], str | None] | None = None,
    reimport: bool = False,
) -> list[Path]:
    """Progress and errors go to `status`. Returns the files the hub had already, under this or another path."""
    duplicates: list[Path] = []
    status.phase, status.event_id = Phase.scanning, event_id
    try:
        event = hub.event(event_id)
        pairs = find_pairs(folder)
        status.total = len(pairs)
        meta = read_metadata([p for pair in pairs for _, p in pair.files])
        hashes = _hash_pairs(pairs, storage, status)

        def look_up(files: Iterable[Path]) -> dict[str, KnownFile]:
            known = hub.known([hashes[p][0] for p in files])
            if reimport:  # a hash that is only a record of a deleted photo counts as new; live duplicates still skip
                known = {h: k for h, k in known.items() if k.photo_id is not None}
            return known

        known = look_up(hashes)

        def nas_dest(local: Path) -> str:
            """Where this source file goes: the event folder, the chosen sub-folder, the mirrored source folders."""
            return dest_dir(storage.at(event["folder"]), subfolder, folder, local, mirror)

        job = _Job(hub, storage, stored_path or storage.stored_path, models_dir, queue.Queue(), status, reimport)
        with _upload_workers(job):
            status.phase = Phase.analyzing
            for pair in pairs:
                if status.aborted:  # stop scheduling new work; already-uploaded files just stay uploaded
                    break
                if any(p not in hashes for _, p in pair.files):  # unreadable, reported already
                    continue
                seen = [known.get(hashes[p][0]) for _, p in pair.files]
                try:
                    pair_dest = {p: nas_dest(p) for _, p in pair.files}
                except ValueError as e:  # a source folder we refuse to mirror; the other pairs carry on
                    status.errors.append(f"{pair.stem}: {e}")
                    status.failed += 1
                    continue
                if any(seen):
                    if not reimport and any(k and k.purged for k in seen):
                        status.previously_deleted += 1
                    if any(k and k.photo_id for k in seen):  # a pair whose photo is gone has nothing to resume or join
                        _resume_uploads(pair, seen, hashes, pair_dest, job)
                        _join_photo(pair, seen, hashes, pair_dest, job)
                    status.skipped += 1
                    duplicates += [p for k, (_, p) in zip(seen, pair.files, strict=True) if k]
                    continue
                try:
                    _analyze_one(pair, event_id, meta, hashes, pair_dest, job)
                    status.analyzed += 1
                except AlreadyImported:  # a copy of a file registered since `known` was read, perhaps by this very run
                    known_now = look_up(p for _, p in pair.files)
                    seen = [known_now.get(hashes[p][0]) for _, p in pair.files]
                    if any(k and k.photo_id for k in seen):
                        _join_photo(pair, seen, hashes, pair_dest, job)
                    status.skipped += 1
                    duplicates += [p for k, (_, p) in zip(seen, pair.files, strict=True) if k]
                except Exception as e:  # one bad file must not stop the other 499
                    status.errors.append(f"{pair.stem}: {e}")
                    status.failed += 1
            status.phase = Phase.uploading
        status.phase = Phase.stopped if status.aborted else Phase.done
    except Exception as e:
        status.errors.append(str(e))
        status.phase = Phase.failed
        log.exception("import failed")
    return duplicates


def _file_in(kind: str, path: Path, hashes: dict[Path, tuple[str, str]], job: _Job) -> FileIn:
    return FileIn(
        kind=kind, name=path.name, size=path.stat().st_size, sha256=hashes[path][0], path=job.stored_path(path)
    )


def _enqueue(upload: _Upload, job: _Job) -> None:
    job.uploads.put(upload)
    job.status.to_upload += 1


def _resume_uploads(
    pair: PhotoPair,
    seen: list[KnownFile | None],
    hashes: dict[Path, tuple[str, str]],
    pair_dest: dict[Path, str],
    job: _Job,
) -> None:
    """Finish the uploads of this pair that an earlier run left pending."""
    for k, (_, local) in zip(seen, pair.files, strict=True):
        if k and not k.uploaded:
            if path := job.stored_path(local):
                try:
                    job.hub.mark_uploaded(k.file_id, path)  # already at its place in storage: just say so
                except HubError as e:
                    job.status.errors.append(f"{pair.stem}: {e}")
            else:
                _enqueue(_Upload(k.file_id, local, hashes[local][1], pair_dest[local], resumed=True), job)


def _join_photo(
    pair: PhotoPair,
    seen: list[KnownFile | None],
    hashes: dict[Path, tuple[str, str]],
    pair_dest: dict[Path, str],
    job: _Job,
) -> None:
    """Add the pair's files the hub lacks (an edited or re-shot JPEG for a RAW imported before) to the photo it has."""
    # a file the hub doesn't have, or (when asked) one it had and purged, which then rejoins its photo
    fresh = [(kind, f) for k, (kind, f) in zip(seen, pair.files, strict=True) if not k or (job.reimport and k.purged)]
    if not fresh:
        return
    try:
        files = [_file_in(kind, f, hashes, job) for kind, f in fresh]
        photo_id = next(k.photo_id for k in seen if k and k.photo_id)
        added = job.hub.add_files(photo_id, files, reimport=job.reimport)
        if any(reg.decision_reset for reg in added):
            job.status.decisions_reset += 1
        registered = {reg.sha256: reg for reg in added}
        for f, (_, local) in zip(files, fresh, strict=True):
            if not f.path:
                _enqueue(_Upload(registered[f.sha256].id, local, hashes[local][1], pair_dest[local]), job)
    except AlreadyImported:  # another import got there first; nothing to do
        pass
    except HubError as e:  # e.g. the photo already had that kind: say so, don't swallow it
        job.status.errors.append(f"{pair.stem}: {e}")


def measured(a: PhotoAnalysis) -> Analysis:
    """What the hub stores of an analysis: the one place a measurement is put on the wire."""
    return Analysis(
        preview_source=a.source,
        exposure=a.quality.exposure,
        mean_luma=a.quality.mean_luma,
        sharpness=a.quality.sharpness,
        dhash=a.quality.dhash,
        faces=[FaceIn.encode(f.box, f.score, f.embedding) for f in a.faces],
        numbers=a.numbers,
    )


def _analyze_one(
    pair: PhotoPair,
    event_id: int,
    meta: dict[Path, Metadata],
    hashes: dict[Path, tuple[str, str]],
    pair_dest: dict[Path, str],
    job: _Job,
) -> None:
    jpeg_meta = meta.get(pair.jpeg) if pair.jpeg else None
    raw_meta = meta.get(pair.raw) if pair.raw else None
    m = raw_meta or jpeg_meta  # the RAW always has full EXIF; an edited or exported JPEG may not
    a = analyze_photo(pair.jpeg, pair.raw, raw_meta, job.models_dir)
    files = [_file_in(kind, p, hashes, job) for kind, p in pair.files]
    # The camera writes its star rating to both files; take the higher in case only one was rated.
    rating = max((x.rating for x in (raw_meta, jpeg_meta) if x), default=0)
    registered = job.hub.register(
        PhotoIn(
            **measured(a).model_dump(),
            event_id=event_id,
            stem=pair.stem,
            captured_at=m.captured_at if m else None,
            camera=m.camera if m else "",
            serial=m.serial if m else "",
            camera_rating=rating,
            files=files,
            reimport=job.reimport,
        ),
        *encode_previews(a.image),
    )
    file_ids = {reg.sha256: reg.id for reg in registered.files}
    for f, (_, local) in zip(files, pair.files, strict=True):
        if not f.path:
            _enqueue(_Upload(file_ids[f.sha256], local, hashes[local][1], pair_dest[local]), job)


def _check_folder_name(part: str) -> None:
    """Names starting with "." climb out (..) or are hidden; those starting with "_" are pics' own, like _incoming."""
    if not part or part.startswith((".", "_")):
        raise ValueError(f"can't use the folder name '{part}' on the NAS: it is empty or starts with '.' or '_'")


def safe_dir(name: str) -> str:
    """Validate a typed folder path for the NAS: no traversal, no hidden or system names; a/b allowed."""
    name = name.strip("/ ").replace("\\", "/")
    if not name:
        return ""
    for part in name.split("/"):
        _check_folder_name(part.strip())
    return name


def dest_dir(event_folder: str, subfolder: str, source_root: Path, local: Path, mirror: bool) -> str:
    """Where a source file lands: the event folder, the chosen sub-folder inside it and, with `mirror`, the
    source's own folder names below `source_root`. Raises ValueError for a name the NAS folder can't have."""
    rel = ""
    if mirror:
        r = local.parent.relative_to(source_root)
        rel = "" if r == Path(".") else r.as_posix()
    for part in "/".join((subfolder, rel)).split("/"):
        if part:
            _check_folder_name(part)
    return join(event_folder, subfolder, rel)


def _upload_worker(uploads: queue.Queue, hub: HubClient, storage: Storage, status: Status):
    while (item := uploads.get()) is not None:
        if status.aborted:
            continue  # skip the rest queued behind the stop: their files stay pending and resume next run
        try:
            path = (item.resumed and _stored_copy(item, item.dest_dir, storage)) or _upload_verified(
                item, item.dest_dir, storage
            )
            hub.mark_uploaded(item.file_id, storage.relative(path))
            with _status_lock:  # `+=` isn't atomic across the upload threads
                status.uploaded += 1
        except Exception as e:
            status.errors.append(f"upload {item.local.name}: {e}")


def _stored_copy(item: _Upload, dest_dir: str, storage: Storage) -> str | None:
    """Where this file already sits in its destination folder, if a run died after the move but before telling
    the hub. Uploading it again would leave a second copy."""
    names = {item.local.name, f"{item.local.stem}-{item.file_id}{item.local.suffix}"}
    size = item.local.stat().st_size
    for f in storage.list_files(dest_dir):
        path = join(dest_dir, f.name)
        if f.name in names and f.size == size and storage.stored_checksum(path) == item.checksum:
            return path
    return None


def _upload_verified(item: _Upload, dest_dir: str, storage: Storage, attempts: int = UPLOAD_ATTEMPTS) -> str:
    # An interrupted PUT leaves a truncated file under the requested name, and this account can't
    # delete it. So upload to _incoming under a unique name, check the hash, and only then move
    # the file into place. A final name can then only ever hold a complete, verified file.
    for attempt in range(1, attempts + 1):
        tmp = join(storage.root, INCOMING, f"{item.file_id}-{int(time.time())}-{item.local.name}")
        try:
            up = storage.upload(item.local, tmp)
        except (StorageError, ConnectionError):  # the link or the storage, not a missing local file
            if attempt == attempts:
                raise
            time.sleep(RETRY_PAUSE_SECONDS * attempt)
            continue
        if up.checksum != item.checksum:
            raise StorageError(f"checksum mismatch after upload; bad copy left at {up.path}")
        dest = join(dest_dir, item.local.name)
        try:
            storage.move(up.path, dest)
        except StorageError:
            # Same name already there (a second camera, or a counter that wrapped): keep both.
            dest = join(dest_dir, f"{item.local.stem}-{item.file_id}{item.local.suffix}")
            storage.move(up.path, dest)
        return dest
    raise AssertionError("unreachable")
