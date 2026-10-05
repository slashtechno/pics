"""One import: find photos in a folder, analyse them here, register them with the hub, upload.

Analysis registers each photo as soon as it's done, so culling can start while the much slower
upload is still running. See docs/importing.md.
"""

import hashlib
import logging
import queue
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from pics.analysis import faces, numbers, quality
from pics.analysis.files import PhotoPair, find_pairs
from pics.analysis.metadata import Metadata, read_metadata
from pics.analysis.preview import THUMB_EDGE, encode_jpeg, load_working_image
from pics.copyparty import Copyparty, CopypartyError, join
from pics.hub.ingest.schemas import FaceIn, FileIn, KnownFile, PhotoIn
from pics.importer.hub_client import AlreadyImported, HubClient, HubError

INCOMING = "_incoming"  # uploads land here, are verified, then moved into place
log = logging.getLogger("pics.importer")  # the terminal shows the whole traceback, the page the one-line reason
_status_lock = threading.Lock()
UPLOAD_WORKERS = 3  # parallel uploads; one stream rarely fills a fast link like the direct cable
THUMB_QUALITY = 78  # grid thumbnails are small and numerous; the large preview uses preview.DEFAULT_QUALITY
UPLOAD_ATTEMPTS = 3  # a flaky wifi or NAS hiccup usually clears within a few seconds
RETRY_PAUSE_SECONDS = 5  # multiplied by the attempt number: 5 s, then 10 s


@dataclass
class Status:
    phase: str = "idle"  # idle | scanning | analyzing | uploading | stopped | done | failed
    event_id: int | None = None
    total: int = 0
    skipped: int = 0  # already imported, in this or another event
    analyzed: int = 0
    to_upload: int = 0
    uploaded: int = 0
    errors: list[str] = field(default_factory=list)
    aborted: bool = False  # the import page asked to stop; analyzed/uploaded work stays as it stands


@dataclass
class _Job:
    """What every photo of one import shares."""

    hub: HubClient
    copyparty: Copyparty
    models_dir: Path
    nas_mount: Path | None
    uploads: "queue.Queue[_Upload | None]"
    status: Status


@dataclass
class _Upload:
    file_id: int
    local: Path
    sha512_prefix: str
    dest_dir: str = ""  # NAS folder this file lands in: the event folder, maybe under a sub-folder
    resumed: bool = False  # an earlier run may have stored it without telling the hub


def hash_file(path: Path) -> tuple[str, str]:
    """sha256 (our duplicate check) and the sha512 prefix copyparty reports, in one read."""
    h256, h512 = hashlib.sha256(), hashlib.sha512()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h256.update(chunk)
            h512.update(chunk)
    return h256.hexdigest(), h512.hexdigest()[:56]


def run_import(
    folder: Path,
    event_id: int,
    hub: HubClient,
    copyparty: Copyparty,
    models_dir: Path,
    status: Status,
    nas_mount: Path | None = None,
    subfolder: str = "",
    mirror: bool = False,
) -> None:
    status.phase, status.event_id = "scanning", event_id
    try:
        event = hub.event(event_id)
        pairs = find_pairs(folder)
        status.total = len(pairs)
        meta = read_metadata([p for pair in pairs for _, p in pair.files])
        hashes = {p: hash_file(p) for pair in pairs for _, p in pair.files}
        known = hub.known([h[0] for h in hashes.values()])

        def nas_dest(local: Path) -> str:
            """Where this card file goes: the event folder, the chosen sub-folder, the mirrored card folders."""
            return dest_dir(event["folder"], subfolder, folder, local, mirror)

        uploads: queue.Queue[_Upload | None] = queue.Queue()
        job = _Job(hub, copyparty, models_dir, nas_mount, uploads, status)
        uploaders = [
            threading.Thread(target=_upload_worker, args=(uploads, hub, copyparty, status)) for _ in range(UPLOAD_WORKERS)
        ]
        for t in uploaders:
            t.start()
        status.phase = "analyzing"
        for pair in pairs:
            if status.aborted:  # stop scheduling new work; already-uploaded files just stay uploaded
                break
            seen = [known.get(hashes[p][0]) for _, p in pair.files]
            try:
                pair_dest = {p: nas_dest(p) for _, p in pair.files}
            except ValueError as e:  # a card folder we refuse to mirror; the other pairs carry on
                status.errors.append(f"{pair.stem}: {e}")
                continue
            if any(seen):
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
        status.phase = "uploading"
        for _ in uploaders:
            uploads.put(None)  # one stop signal per worker
        for t in uploaders:
            t.join()
        status.phase = "stopped" if status.aborted else "done"
    except Exception as e:
        status.errors.append(str(e))
        status.phase = "failed"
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
        if k and not k.uploaded and not _nas_path(local, job.nas_mount, job.copyparty.root):
            job.uploads.put(_Upload(k.file_id, local, hashes[local][1], pair_dest[local], resumed=True))
            job.status.to_upload += 1
    fresh = [(kind, f) for k, (kind, f) in zip(seen, pair.files, strict=True) if not k]
    if not fresh:
        return
    try:
        files = [
            FileIn(
                kind=kind,
                name=f.name,
                size=f.stat().st_size,
                sha256=hashes[f][0],
                path=_nas_path(f, job.nas_mount, job.copyparty.root),
            )
            for kind, f in fresh
        ]
        photo_id = next(k.photo_id for k in seen if k)
        registered = {reg.sha256: reg for reg in job.hub.add_files(photo_id, files)}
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
    img = load_working_image(pair.jpeg, pair.raw, raw_meta)
    found = faces.detect(img, job.models_dir)
    boxes = [f.box for f in found]
    q = quality.measure(img, boxes)
    # Torso crops for jersey numbers need full resolution; skip that decode when there's nobody in frame
    full = load_working_image(pair.jpeg, pair.raw, raw_meta, edge=None) if found else None
    jersey_numbers = numbers.read_numbers(img, full, found)
    files = [
        FileIn(
            kind=kind,
            name=p.name,
            size=p.stat().st_size,
            sha256=hashes[p][0],
            path=_nas_path(p, job.nas_mount, job.copyparty.root),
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
            exposure=q.exposure,
            mean_luma=q.mean_luma,
            sharpness=q.sharpness,
            dhash=q.dhash,
            files=files,
            faces=[FaceIn.encode(f.box, f.score, f.embedding) for f in found],
            numbers=jersey_numbers,
        ),
        thumb=encode_jpeg(img, THUMB_EDGE, quality=THUMB_QUALITY),
        large=encode_jpeg(img),
    )
    file_ids = {reg.sha256: reg.id for reg in registered.files}
    for f, (_, local) in zip(files, pair.files, strict=True):
        if not f.path:
            job.uploads.put(_Upload(file_ids[f.sha256], local, hashes[local][1], pair_dest[local]))
            job.status.to_upload += 1


def _nas_path(local: Path, nas_mount: Path | None, root: str) -> str | None:
    """A file inside the mounted photos volume is already on the NAS: index it where it is."""
    if nas_mount and local.resolve().is_relative_to(nas_mount.resolve()):
        return join(root, local.resolve().relative_to(nas_mount.resolve()).as_posix())
    return None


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
    """Where a card file lands: the event folder, the chosen sub-folder inside it, and — with `mirror` —
    the card's own folder names below `source_root`, mirrored. Typed or mirrored names must be plain:
    no traversal, nothing starting with '.' or '_' (copyparty's own dirs, like _incoming)."""
    rel = ""
    if mirror:
        r = local.parent.relative_to(source_root)
        rel = "" if r == Path(".") else r.as_posix()
    for part in "/".join((subfolder, rel)).split("/"):
        if part and (part in (".", "..") or part.startswith((".", "_"))):
            raise ValueError(f"can't use the folder name '{part}' on the NAS")
    return join(event_folder, subfolder, rel)


def _upload_worker(uploads: queue.Queue, hub: HubClient, copyparty: Copyparty, status: Status):
    while (item := uploads.get()) is not None:
        if status.aborted:
            continue  # skip the rest queued behind the stop: their files stay pending and resume next run
        try:
            path = (item.resumed and _stored_copy(item, item.dest_dir, copyparty)) or _upload_verified(
                item, item.dest_dir, copyparty
            )
            hub.mark_uploaded(item.file_id, path)
            with _status_lock:  # `+=` isn't atomic across the upload threads
                status.uploaded += 1
        except Exception as e:
            status.errors.append(f"upload {item.local.name}: {e}")


def _stored_copy(item: _Upload, dest_dir: str, copyparty: Copyparty) -> str | None:
    """Where this file already sits in its destination folder, if a run died after the move but before telling
    the hub. Uploading it again would leave a second copy."""
    names = {item.local.name, f"{item.local.stem}-{item.file_id}{item.local.suffix}"}
    size = item.local.stat().st_size
    for f in copyparty.list_files(dest_dir):
        path = join(dest_dir, f["name"])
        if f["name"] in names and f["size"] == size and copyparty.sha512_of(path) == item.sha512_prefix:
            return path
    return None


def _upload_verified(item: _Upload, dest_dir: str, copyparty: Copyparty, attempts: int = UPLOAD_ATTEMPTS) -> str:
    # An interrupted PUT leaves a truncated file under the requested name, and this account can't
    # delete it. So upload to _incoming under a unique name, check the hash, and only then move
    # the file into place. A final name can then only ever hold a complete, verified file.
    for attempt in range(1, attempts + 1):
        tmp = join(copyparty.root, INCOMING, f"{item.file_id}-{int(time.time())}-{item.local.name}")
        try:
            up = copyparty.upload(item.local, tmp)
        except (httpx.TransportError, CopypartyError, ConnectionError):  # the link or NAS, not a missing local file
            if attempt == attempts:
                raise
            time.sleep(RETRY_PAUSE_SECONDS * attempt)
            continue
        if up.sha512_prefix != item.sha512_prefix:
            raise CopypartyError(f"checksum mismatch after upload; bad copy left at {up.path}")
        dest = join(dest_dir, item.local.name)
        try:
            copyparty.move(up.path, dest)
        except CopypartyError:
            # Same name already there (a second camera, or a counter that wrapped): keep both.
            dest = join(dest_dir, f"{item.local.stem}-{item.file_id}{item.local.suffix}")
            copyparty.move(up.path, dest)
        return dest
    raise AssertionError("unreachable")
