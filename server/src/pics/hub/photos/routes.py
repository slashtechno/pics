from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pics.analysis.bursts import Frame, group
from pics.copyparty import Copyparty
from pics.hub.db import get_db
from pics.hub.deps import Previews, get_copyparty, get_previews
from pics.hub.events.models import Event
from pics.hub.events.routes import get_event
from pics.hub.photos.models import Decision, FileState, Photo
from pics.hub.photos.order import CAPTURE_ORDER, arrange
from pics.hub.share.access import may_a_guest_see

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


def get_photo(photo_id: int, db: Session = Depends(get_db)) -> Photo:
    photo = db.get(Photo, photo_id)
    if not photo:
        raise HTTPException(404, "No such photo")
    return photo


def require_live(photo: Photo) -> Photo:
    """Photos of a deleted or canary event are read-only; every write and export goes through here."""
    if photo.event.deleted or photo.event.is_canary:
        raise HTTPException(404, "No such photo")
    return photo


def get_live_photo(photo: Photo = Depends(get_photo)) -> Photo:
    return require_live(photo)


@router.get("/events/{event_id}/photos")
def list_photos(
    sort: str = "", event: Event = Depends(get_event), db: Session = Depends(get_db)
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


@router.get("/photos/{photo_id}/preview/{size}", response_class=FileResponse)
def preview(
    size: Literal["thumb", "large"], photo: Photo = Depends(get_photo), previews: Previews = Depends(get_previews)
):
    return FileResponse(
        previews.path(photo.id, size),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.get("/photos/{photo_id}/original/{kind}", response_class=StreamingResponse)
def original(
    kind: Literal["jpeg", "raw"], photo: Photo = Depends(get_photo), copyparty: Copyparty = Depends(get_copyparty)
):
    """The untouched file from the NAS, for zooming to 100% or editing."""
    f = photo.file(kind)
    path = f and (f.path if f.state == FileState.present else f.trash_path if f.state == FileState.trashed else None)
    if not path:
        raise HTTPException(404, f"No {kind} file on the NAS for this photo")

    def body():
        with copyparty.stream(path) as r:
            yield from r.iter_bytes(1 << 20)

    return StreamingResponse(
        body(),
        media_type="image/jpeg" if kind == "jpeg" else "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{f.name}"'},
    )
