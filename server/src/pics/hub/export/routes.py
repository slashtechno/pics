"""Take photos out of pics: one file, or a zip of many.

You choose the files (the RAW, the JPEG, or both) and, for the JPEG, how it is treated. With none of
`reduce`, `watermark` and `hidden_mark` it is the camera JPEG exactly as stored; with any of them it is
drawn again, which strips the camera's metadata (GPS, serial) and adds the © tag when Artist is set.
`reduce` is REDUCED_EDGE px, the one reduced size. The RAW is always the stored file, never touched.
A photo kept as RAW only gives the JPEG the camera embedded in it. Rejected photos are never exported.
"""

import io
import re
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import partial
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pics.analysis.metadata import extract_tagged_preview, read_metadata_bytes
from pics.analysis.preview import open_embedded, open_jpeg
from pics.config import HubSettings
from pics.hub.deps import get_db, get_settings, get_storage
from pics.hub.events.deps import get_event
from pics.hub.events.models import Event
from pics.hub.photos.models import Decision, FileState, Photo
from pics.hub.settings.effective import RuntimeOut, effective
from pics.hub.share.render import REDUCED_EDGE, render_for_event
from pics.storage import Storage

router = APIRouter(tags=["export"])

MAX_EXPORT_IDS = 5000
Entry = tuple[str, Callable[[], bytes]]  # a name in the zip, and what makes its bytes when it is written


@dataclass
class ExportOptions:
    raw: bool = False
    jpeg: bool = True
    reduce: bool = False
    watermark: bool = False
    hidden_mark: bool = False

    @property
    def redrawn(self) -> bool:
        return self.reduce or self.watermark or self.hidden_mark


def _present(photo: Photo, kind: str):
    """The photo's file of this kind, if it is still on the photos volume (a trashed file is on the trash volume)."""
    f = photo.file(kind)
    return f if f and f.state == FileState.present else None


def _jpeg_bytes(photo: Photo, options: ExportOptions, storage: Storage, runtime: RuntimeOut, event: Event) -> bytes:
    jpeg, raw = _present(photo, "jpeg"), _present(photo, "raw")
    if not options.redrawn:
        if jpeg:
            return storage.read(jpeg.path)
        data = storage.read(raw.path)
        return extract_tagged_preview(data, read_metadata_bytes(data).preview_tag)
    edge = REDUCED_EDGE if options.reduce else None
    img = open_jpeg(storage.read(jpeg.path), edge) if jpeg else open_embedded(storage.read(raw.path), edge)
    return render_for_event(
        img, event, runtime, options.reduce, stamp=options.watermark, hidden_mark=options.hidden_mark
    )


def _unique(name: str, photo: Photo, used: set[str]) -> str:
    """A second camera's files can share a name; the photo's id tells them apart."""
    if name in used:
        path = PurePosixPath(name)
        name = str(path.with_name(f"{path.stem}-{photo.id}{path.suffix}"))
    used.add(name)
    return name


def _entries(photos: list[Photo], options: ExportOptions, storage: Storage, runtime: RuntimeOut, event: Event):
    """What goes out, in order. A photo with no file of a kind that was asked for has no entry of that kind."""
    entries: list[Entry] = []
    used: set[str] = set()
    for photo in photos:
        if options.jpeg and (_present(photo, "jpeg") or _present(photo, "raw")):
            name = _unique(f"{photo.stem}.jpg", photo, used)
            entries.append((name, partial(_jpeg_bytes, photo, options, storage, runtime, event)))
        raw = _present(photo, "raw")
        if options.raw and raw:
            entries.append((_unique(f"raw/{raw.name}", photo, used), partial(storage.read, raw.path)))
    return entries


class _Sink(io.RawIOBase):
    """Collects what zipfile writes so it can be sent as it's produced. Unseekable on purpose: zipfile
    then writes sizes after each file instead of going back, which a stream can't do."""

    def __init__(self):
        self.chunks: list[bytes] = []
        self.pos = 0

    def writable(self):
        return True

    def tell(self):
        return self.pos

    def write(self, b):
        self.chunks.append(bytes(b))
        self.pos += len(b)
        return len(b)

    def drain(self) -> bytes:
        out, self.chunks = b"".join(self.chunks), []
        return out


def _zip(entries: list[Entry]) -> Iterator[bytes]:
    sink = _Sink()
    with zipfile.ZipFile(sink, "w", zipfile.ZIP_STORED) as zf:  # JPEGs don't compress, and RAWs barely do
        for name, make in entries:
            zf.writestr(name, make())
            yield sink.drain()
    yield sink.drain()


@router.get("/events/{event_id}/export", response_class=StreamingResponse)
def export(
    min_rating: int = 0,
    ids: str = "",
    options: ExportOptions = Depends(),
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    settings: HubSettings = Depends(get_settings),
):
    """The event's photos of at least `min_rating` stars (unrated count as 3), or the comma-separated `ids`: the one file if that
    is all there is, else a zip."""
    if not (options.raw or options.jpeg):
        raise HTTPException(422, "Choose the RAW, the JPEG or both")
    query = select(Photo).where(Photo.event_id == event.id, Photo.decision != Decision.reject)
    if ids:
        parts = ids.split(",")
        if len(parts) > MAX_EXPORT_IDS:
            raise HTTPException(422, f"At most {MAX_EXPORT_IDS} ids per export")
        query = query.where(Photo.id.in_([int(i) for i in parts if re.fullmatch(r"[0-9]{1,18}", i)]))
    photos = [
        p
        for p in db.scalars(query.options(selectinload(Photo.files)).order_by(Photo.captured_at))
        if p.stars >= min_rating
    ]
    entries = _entries(photos, options, storage, effective(db, settings), event)
    if not entries:
        # A photo still uploading has no file on the NAS yet, which is also why it can't kill a zip
        raise HTTPException(404, "Nothing to export: no matching photo has those files on the NAS yet")
    if len(entries) == 1:
        name, make = entries[0]
        name = PurePosixPath(name).name
        media = "image/jpeg" if name.endswith(".jpg") else "application/octet-stream"
        return Response(make(), media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})
    filename = re.sub(r"[^A-Za-z0-9._-]+", "-", event.name).strip("-") + ".zip"
    return StreamingResponse(
        _zip(entries),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
