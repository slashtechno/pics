"""Take photos out of pics: one JPEG, or a zip of many.

`full` is the camera JPEG untouched (the JPEG embedded in the RAW if that's all that was kept):
full quality, camera tags and capture date intact, never touched by watermarks. `small` is
REDUCED_EDGE px (docs one number for every reduced copy), camera metadata stripped, the © tag
added when Artist is set, the event's watermark if it's on, and the event's hidden mark if it's
on. Rejected photos are never exported.
"""

import io
import re
import zipfile
from collections.abc import Iterator
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pics.analysis.metadata import extract_preview, read_metadata_bytes
from pics.analysis.preview import open_jpeg
from pics.config import HubSettings
from pics.copyparty import Copyparty
from pics.hub.db import get_db
from pics.hub.deps import get_copyparty, get_settings
from pics.hub.events.models import Event
from pics.hub.events.routes import get_event
from pics.hub.photos.models import Decision, FileState, Photo
from pics.hub.photos.routes import get_photo
from pics.hub.settings_runtime import Runtime, effective
from pics.hub.share import hidden, identity
from pics.hub.share.hidden import hidden_payload_for
from pics.hub.share.render import REDUCED_EDGE, render
from pics.hub.share.watermark import watermark

router = APIRouter(tags=["export"])

Target = Literal["full", "small"]


def _jpeg_bytes(photo: Photo, copyparty: Copyparty) -> bytes:
    jpeg, raw = photo.file("jpeg"), photo.file("raw")
    if jpeg and jpeg.state == FileState.present:
        return copyparty.read(jpeg.path)
    if raw and raw.state == FileState.present:
        data = copyparty.read(raw.path)
        return extract_preview(data, read_metadata_bytes(data).preview_tag)
    raise HTTPException(404, f"{photo.stem} has no file on the NAS to export")


def has_exportable_file(photo: Photo) -> bool:
    """What _jpeg_bytes accepts: the camera JPEG, or the RAW with the embedded preview. Only files still
    on the photos volume count (a trashed file's path is gone from the NAS; it's on the trash volume)."""
    jpeg, raw = photo.file("jpeg"), photo.file("raw")
    return bool((jpeg and jpeg.state == FileState.present) or (raw and raw.state == FileState.present))


def export_jpeg(
    photo: Photo,
    target: Target,
    copyparty: Copyparty,
    settings: HubSettings,
    watermarked: bool,  # named so it can't shadow the watermark() renderer
    runtime: Runtime,
    event: Event | None = None,
) -> bytes:
    data = _jpeg_bytes(photo, copyparty)
    if target == "full":
        return data  # untouched: the one copy that keeps the camera's own metadata
    lines = identity.watermark_lines(runtime, event.watermark_website, event.watermark_instagram) if event else []
    mark = watermark(tuple(lines)) if watermarked else None
    body = render(open_jpeg(data, REDUCED_EDGE), mark, runtime.artist, reduced=True)
    if event and event.hidden_mark:
        body = hidden.embed(body, hidden_payload_for(event))
    return body


@router.get("/photos/{photo_id}/export/{target}", response_class=Response)
def export_one(
    target: Target,
    photo: Photo = Depends(get_photo),
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
    settings: HubSettings = Depends(get_settings),
):
    event = db.get(Event, photo.event_id)
    if event.is_canary or photo.decision == Decision.reject:
        raise HTTPException(404, "No such photo")
    body = export_jpeg(photo, target, copyparty, settings, event.watermark, effective(db, settings), event)
    return Response(
        body, media_type="image/jpeg", headers={"Content-Disposition": f'attachment; filename="{photo.stem}.jpg"'}
    )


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


def _zip(
    photos: list[Photo],
    target: Target,
    copyparty: Copyparty,
    settings: HubSettings,
    event: Event,
    runtime: Runtime,
) -> Iterator[bytes]:
    sink, used = _Sink(), set()
    with zipfile.ZipFile(sink, "w", zipfile.ZIP_STORED) as zf:  # JPEGs don't compress
        for photo in photos:
            if not has_exportable_file(photo):
                continue  # still uploading (rare: the route pre-filtered); a dead photo must not kill the zip
            name = f"{photo.stem}.jpg" if f"{photo.stem}.jpg" not in used else f"{photo.stem}-{photo.id}.jpg"
            used.add(name)
            zf.writestr(name, export_jpeg(photo, target, copyparty, settings, event.watermark, runtime, event))
            raw = photo.file("raw")
            if target == "full" and raw and raw.state == FileState.present:
                zf.writestr(f"raw/{raw.name}", copyparty.read(raw.path))  # full-quality zips archive the RAWs
            yield sink.drain()
    yield sink.drain()


@router.get("/events/{event_id}/export", response_class=StreamingResponse)
def export_many(
    target: Target,
    min_rating: int = 0,
    ids: str = "",
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
    settings: HubSettings = Depends(get_settings),
):
    """A zip of the event's photos rated at least `min_rating`, or of the comma-separated `ids`."""
    query = select(Photo).where(Photo.event_id == event.id, Photo.decision != Decision.reject)
    if ids:
        query = query.where(Photo.id.in_([int(i) for i in ids.split(",") if i.isdigit()]))
    photos = list(
        db.scalars(
            query.where(Photo.rating >= min_rating).options(selectinload(Photo.files)).order_by(Photo.captured_at)
        )
    )
    if not photos:
        raise HTTPException(404, "No photos match")
    photos = [p for p in photos if has_exportable_file(p)]  # a still-uploading photo must not kill the zip
    if not photos:
        raise HTTPException(404, "None of those photos are on the NAS yet — wait for the upload")
    filename = re.sub(r"[^A-Za-z0-9._-]+", "-", f"{event.name}-{target}").strip("-") + ".zip"
    return StreamingResponse(
        _zip(photos, target, copyparty, settings, event, effective(db, settings)),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
