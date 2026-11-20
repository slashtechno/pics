"""One import: find photos in a folder, analyse them here, register them with the hub, upload.

Analysis registers each photo as soon as it's done, so culling can start while the much slower
upload is still running. See docs/importing.md.
"""

import hashlib
import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from pics.analysis.files import PhotoPair, find_pairs
from pics.analysis.metadata import Metadata, read_metadata
from pics.analysis.photo import analyze_photo
from pics.analysis.preview import encode_previews
from pics.hub.ingest.schemas import FaceIn, FileIn, KnownFile, PhotoIn
from pics.importer.hub_client import AlreadyImported, HubClient, HubError
from pics.storage import Storage, StorageError, join

INCOMING = "_incoming"  # uploads land here, are verified, then moved into place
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
    analyzed: int = 0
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
) -> None:
    status.phase, status.event_id = Phase.scanning, event_id
    try:
        event = hub.event(event_id)
        pairs = find_pairs(folder)
        status.total = len(pairs)
        meta = read_metadata([p for pair in pairs for _, p in pair.files])
        hashes = {p: hash_file(p, storage) for pair in pairs for _, p in pair.files}
        known = hub.known([h[0] for h in hashes.values()])
        if reimport:  # a hash that is only a record of a deleted photo counts as new; live duplicates still skip
            known = {h: k for h, k in known.items() if k.photo_id is not None}

        def nas_dest(local: Path) -> str:
            """Where this source file goes: the event folder, the chosen sub-folder, the mirrored source folders."""
            return dest_dir(storage.at(event["folder"]), subfolder, folder, local, mirror)

        uploads: queue.Queue[_Upload | None] = queue.Queue()
        job = _Job(hub, storage, stored_path or storage.stored_path, models_dir, uploads, status, reimport)
        uploaders = [
            threading.Thread(target=_upload_worker, args=(uploads, hub, storage, status)) for _ in range(UPLOAD_WORKERS)
        ]
        for t in uploaders:
            t.start()
        status.phase = Phase.analyzing
        for pair in pairs:
            if status.aborted:  # stop scheduling new work; already-uploaded files just stay uploaded
                break
            seen = [known.get(hashes[p][0]) for _, p in pair.files]
            try:
                pair_dest = {p: nas_dest(p) for _, p in pair.files}
            except ValueError as e:  # a source folder we refuse to mirror; the other pairs carry on
                status.errors.append(f"{pair.stem}: {e}")
                continue
            if any(seen):
                if not reimport and any(k and k.purged for k in seen):
                    status.previously_deleted += 1
                if any(k and k.photo_id for k in seen):  # a pair whose photo is gone has nothing to resume or join
                    _resume_known(pair, seen, hashes, pair_dest, job)
                status.skipped += 1
                continue
            try:
                _analyze_one(pair, event_id, meta, hashes, pair_dest, job)
            except AlreadyImported:
                status.skipped += 1
                continue
            except Exception as e:  # one bad file must not stop the other 499
                status.errors.append(f"{pair.stem}: {e}")
            status.analyzed += 1
        status.phase = Phase.uploading
        for _ in uploaders:
            uploads.put(None)  # one stop signal per worker
        for t in uploaders:
            t.join()
        status.phase = Phase.stopped if status.aborted else Phase.done
    except Exception as e:
        status.errors.append(str(e))
        status.phase = Phase.failed
        log.exception("import failed")


def _resume_known(
    pair: PhotoPair,
    seen: list[KnownFile | None],
    hashes: dict[Path, tuple[str, str]],
    pair_dest: dict[Path, str],
    job: _Job,
) -> None:
    """A pair imported before: analyse nothing. Resume any upload an earlier run didn't finish, and
    register a file the pair gained later (an edited or re-shot JPEG for a RAW imported before),
    which would otherwise be skipped as "known"."""
    for k, (_, local) in zip(seen, pair.files, strict=True):
        if k and not k.uploaded:
            if path := job.stored_path(local):
                try:
                    job.hub.mark_uploaded(k.file_id, path)  # already at its place in storage: just say so
                except HubError as e:
                    job.status.errors.append(f"{pair.stem}: {e}")
            else:
                job.uploads.put(_Upload(k.file_id, local, hashes[local][1], pair_dest[local], resumed=True))
                job.status.to_upload += 1
    # a file the hub doesn't have, or (when asked) one it had and purged, which then rejoins its photo
    fresh = [(kind, f) for k, (kind, f) in zip(seen, pair.files, strict=True) if not k or (job.reimport and k.purged)]
    if not fresh:
        return
    try:
        files = [
            FileIn(
                kind=kind,
                name=f.name,
                size=f.stat().st_size,
                sha256=hashes[f][0],
                path=job.stored_path(f),
            )
            for kind, f in fresh
        ]
        photo_id = next(k.photo_id for k in seen if k and k.photo_id)
        added = job.hub.add_files(photo_id, files, reimport=job.reimport)
        if any(reg.decision_reset for reg in added):
            job.status.decisions_reset += 1
        registered = {reg.sha256: reg for reg in added}
        for f, (_, local) in zip(files, fresh, strict=True):
            if not f.path:
                job.uploads.put(_Upload(registered[f.sha256].id, local, hashes[local][1], pair_dest[local]))
                job.status.to_upload += 1
    except AlreadyImported:  # another import got there first; nothing to do
        pass
    except HubError as e:  # e.g. the photo already had that kind: say so, don't swallow it
        job.status.errors.append(f"{pair.stem}: {e}")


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
    q = a.quality
    files = [
        FileIn(
            kind=kind,
            name=p.name,
            size=p.stat().st_size,
            sha256=hashes[p][0],
            path=job.stored_path(p),
        )
        for kind, p in pair.files
    ]
    # The camera writes its star rating to both files; take the higher in case only one was rated.
    rating = max((x.rating for x in (raw_meta, jpeg_meta) if x), default=0)
    registered = job.hub.register(
        PhotoIn(
            event_id=event_id,
            stem=pair.stem,
            captured_at=m.captured_at if m else None,
            camera=m.camera if m else "",
            serial=m.serial if m else "",
            camera_rating=rating,
            preview_source=a.source,
            exposure=q.exposure,
            mean_luma=q.mean_luma,
            sharpness=q.sharpness,
            dhash=q.dhash,
            files=files,
            faces=[FaceIn.encode(f.box, f.score, f.embedding) for f in a.faces],
            numbers=a.numbers,
            reimport=job.reimport,
        ),
        *encode_previews(a.image),
    )
    file_ids = {reg.sha256: reg.id for reg in registered.files}
    for f, (_, local) in zip(files, pair.files, strict=True):
        if not f.path:
            job.uploads.put(_Upload(file_ids[f.sha256], local, hashes[local][1], pair_dest[local]))
            job.status.to_upload += 1


def safe_dir(name: str, what: str = "sub-folder") -> str:
    """Validate a typed folder path for the NAS: no traversal, no hidden or system names; a/b allowed."""
    name = name.strip("/ ").replace("\\", "/")
    if not name:
        return ""
    for part in name.split("/"):
        part = part.strip()
        if not part or part in (".", "..") or part.startswith((".", "_")):
            raise ValueError(f"{what} '{part or name}' isn't usable as a folder name on the NAS")
    return name


def dest_dir(event_folder: str, subfolder: str, source_root: Path, local: Path, mirror: bool) -> str:
    """Where a source file lands: the event folder, the chosen sub-folder inside it, and — with `mirror` —
    the source's own folder names below `source_root`, mirrored. Typed or mirrored names must be plain:
    no traversal, nothing starting with '.' or '_' (copyparty's own dirs, like _incoming)."""
    rel = ""
    if mirror:
        r = local.parent.relative_to(source_root)
        rel = "" if r == Path(".") else r.as_posix()
    for part in "/".join((subfolder, rel)).split("/"):
        if part and (part in (".", "..") or part.startswith((".", "_"))):
            raise ValueError(f"can't use the folder name '{part}' on the NAS")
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
