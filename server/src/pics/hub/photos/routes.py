from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pics.analysis.bursts import Frame, group
from pics.analysis.preview import Source
from pics.hub.deps import get_db, get_previews, get_storage
from pics.hub.events.deps import get_event
from pics.hub.events.models import Event
from pics.hub.photos.deps import get_live_photo, get_photo, require_live
from pics.hub.photos.models import Decision, FileState, Photo
from pics.hub.photos.order import CAPTURE_ORDER, arrange
from pics.hub.photos.source import NoSource, best_jpeg_file
from pics.hub.previews import Previews
from pics.hub.share.access import may_a_guest_see
from pics.hub.trash.plan import in_trash
from pics.storage import Storage

router = APIRouter(tags=["photos"])


class FileOut(BaseModel):
    id: int
    kind: str
    name: str
    size: int
    state: FileState


class PhotoOut(BaseModel):
    id: int
    stem: str
    captured_at: datetime | None
    camera: str
    camera_rating: int
    rating: int
    decision: Decision
    shared: bool
    exposure: str
    sharpness: float
    face_count: int
    numbers: list[str]
    files: list[FileOut]
    preview_source: Source | None  # the file the thumb and the large preview were cut from; the loupe shows it
    preview_rev: (
        str  # changes when they are cut again; the web puts it in the image URLs so they can be cached for good
    )
    burst_id: int | None  # id of the burst's first frame; shared by every frame in it
    burst_size: int
    burst_best: bool  # sharpest frame of its burst


class PhotoPatch(BaseModel):
    rating: int | None = Field(None, ge=0, le=5)
    decision: Decision | None = None
    shared: bool | None = None


class BulkPatch(BaseModel):
    photo_ids: list[int]
    decision: Decision | None = None
    shared: bool | None = None


@router.get("/events/{event_id}/photos")
def list_photos(
    sort: str = "",
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
) -> list[PhotoOut]:
    """The event's photos, in the order asked for — empty `sort` means the event's own choice."""
    photos = db.scalars(
        select(Photo)
        .where(Photo.event_id == event.id)
        .options(selectinload(Photo.files), selectinload(Photo.faces), selectinload(Photo.numbers))
        .order_by(*CAPTURE_ORDER)
    ).all()
    bursts = group([Frame(p.id, p.serial, p.captured_at, p.dhash, p.sharpness) for p in photos])
    photos = arrange(photos, sort or event.sort, bursts)
    burst_of = {pid: b for b in bursts for pid in b.ids}
    out = []
    for p in photos:
        b = burst_of.get(p.id)
        source, rev = previews.stamp(p.id)
        out.append(
            PhotoOut(
                id=p.id,
                stem=p.stem,
                captured_at=p.captured_at,
                camera=p.camera,
                camera_rating=p.camera_rating,
                rating=p.rating,
                decision=p.decision,
                shared=p.shared,
                exposure=p.exposure,
                sharpness=p.sharpness,
                face_count=len(p.faces),
                numbers=[n.number for n in p.numbers],
                files=[FileOut(id=f.id, kind=f.kind, name=f.name, size=f.size, state=f.state) for f in p.files],
                preview_source=source,
                preview_rev=rev,
                burst_id=b.ids[0] if b else None,
                burst_size=len(b.ids) if b else 1,
                burst_best=bool(b and b.best_id == p.id),
            )
        )
    return out


def _change(photo: Photo, patch: PhotoPatch) -> str | None:
    """Apply one edit, or say why it's not allowed. Single and bulk edits both go through here — which
    is also where the event's cover is defended, since a decision or a share flag is exactly what can
    stop it being a photo guests may see."""
    if in_trash(photo) and (patch.decision not in (Decision.keep_both, Decision.reject) or patch.rating is not None or patch.shared is not None):
        return "This photo is in the trash. Restore it first."  # Keep all is the restore; Reject takes it back before apply
    decision = patch.decision or photo.decision
    if patch.decision == Decision.keep_jpeg and not photo.file("jpeg"):
        return "This photo has no JPEG, so it can't be JPEG only"
    if patch.decision == Decision.keep_raw and not photo.file("raw"):
        return "This photo has no RAW, so it can't be RAW only"
    if patch.shared and decision == Decision.reject:
        return "Rejected photos can't be shared"
    if patch.rating is not None:
        photo.rating = patch.rating
    if patch.shared is not None:
        photo.shared = patch.shared
    photo.decision = decision
    if decision == Decision.reject:
        photo.shared = False  # rejecting always takes a photo out of the share page
    if photo.event.cover_photo_id == photo.id and not may_a_guest_see(photo):
        # The event's cover has to be one guests may see, so this edit hands the choice back to the
        # event: the card and the home page fall back together instead of drifting apart.
        photo.event.cover_photo_id = None
    return None


@router.patch("/photos/{photo_id}", status_code=204)
def update_photo(body: PhotoPatch, photo: Photo = Depends(get_live_photo), db: Session = Depends(get_db)) -> None:
    if error := _change(photo, body):
        raise HTTPException(400, error)
    db.commit()


class BulkResult(BaseModel):
    changed: int
    skipped: int  # e.g. "JPEG only" on photos without a JPEG, or sharing rejected ones


@router.post("/photos/bulk")
def bulk_update(body: BulkPatch, db: Session = Depends(get_db)) -> BulkResult:
    patch = PhotoPatch(decision=body.decision, shared=body.shared)
    photos = db.scalars(select(Photo).where(Photo.id.in_(body.photo_ids)).options(selectinload(Photo.files))).all()
    for p in photos:
        require_live(p)
    skipped = sum(_change(p, patch) is not None for p in photos)
    db.commit()
    return BulkResult(changed=len(photos) - skipped, skipped=skipped)


def cache_for(previews: Previews, photo: Photo, v: str | None) -> dict[str, str]:
    """A URL that carries the photo's current revision never changes meaning, so it is cached for good.
    One without it, or with an old one, is checked each time: it can't get stuck on the wrong bytes."""
    current = v is not None and v == previews.rev(photo.id)
    return {"Cache-Control": "private, max-age=31536000, immutable" if current else "private, no-cache"}


@router.get("/photos/{photo_id}/preview/{size}", response_class=FileResponse)
def preview(
    size: Literal["thumb", "large"],
    v: str | None = None,
    photo: Photo = Depends(get_photo),
    previews: Previews = Depends(get_previews),
):
    path = previews.path(photo.id, size)
    if not path.exists():  # being re-cut right now, or lost: the sweep builds it again
        raise HTTPException(404, "This preview is being rebuilt")
    return FileResponse(path, media_type="image/jpeg", headers=cache_for(previews, photo, v))


@router.get("/photos/{photo_id}/full", response_class=Response)
def full_size(
    v: str | None = None,
    photo: Photo = Depends(get_photo),
    storage: Storage = Depends(get_storage),
    previews: Previews = Depends(get_previews),
):
    """For zooming to 100%: the photo's picture at full size, as a JPEG file (see `source.py` for which file).
    It follows the same revision as the previews: whatever changes the best file re-cuts them."""
    try:
        body, source = best_jpeg_file(photo, storage)
    except NoSource:
        raise HTTPException(404, "No JPEG or RAW on the NAS for this photo") from None
    headers = cache_for(previews, photo, v) | {"X-Picture-Source": source}
    return Response(body, media_type="image/jpeg", headers=headers)
