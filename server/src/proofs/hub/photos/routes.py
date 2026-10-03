from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from proofs.analysis.bursts import Frame, group
from proofs.copyparty import Copyparty
from proofs.hub.db import get_db
from proofs.hub.deps import Previews, get_copyparty, get_previews
from proofs.hub.events.models import Event
from proofs.hub.events.routes import get_event
from proofs.hub.photos.models import Decision, FileState, Photo, PhotoFile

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


class BulkDecision(BaseModel):
    photo_ids: list[int]
    decision: Decision


def get_photo(photo_id: int, db: Session = Depends(get_db)) -> Photo:
    photo = db.get(Photo, photo_id)
    if not photo:
        raise HTTPException(404, "No such photo")
    return photo


@router.get("/events/{event_id}/photos")
def list_photos(event: Event = Depends(get_event), db: Session = Depends(get_db)) -> list[PhotoOut]:
    photos = db.scalars(
        select(Photo)
        .where(Photo.event_id == event.id)
        .options(selectinload(Photo.files), selectinload(Photo.faces), selectinload(Photo.numbers))
        .order_by(Photo.captured_at, Photo.stem)
    ).all()
    bursts = group([Frame(p.id, p.serial, p.captured_at, p.dhash, p.sharpness) for p in photos])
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


@router.patch("/photos/{photo_id}", status_code=204)
def update_photo(body: PhotoPatch, photo: Photo = Depends(get_photo), db: Session = Depends(get_db)) -> None:
    if body.decision == Decision.keep_jpeg and not photo.file("jpeg"):
        raise HTTPException(400, "This photo has no JPEG; keep it as RAW or reject it")
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(photo, field, value)
    db.commit()


@router.post("/photos/decision", status_code=204)
def bulk_decision(body: BulkDecision, db: Session = Depends(get_db)) -> None:
    query = update(Photo).where(Photo.id.in_(body.photo_ids))
    if body.decision == Decision.keep_jpeg:
        # RAW-only photos can't drop their RAW; leave them as they are
        query = query.where(Photo.files.any(PhotoFile.kind == "jpeg"))
    db.execute(query.values(decision=body.decision))
    db.commit()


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
