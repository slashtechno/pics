"""Endpoints the importer calls. Owner auth (bearer token), like every non-public route."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from proofs.hub.db import get_db
from proofs.hub.deps import Previews, get_previews
from proofs.hub.events.models import Event
from proofs.hub.ingest.schemas import (
    KnownFile,
    KnownIn,
    PhotoIn,
    Registered,
    RegisteredFile,
    UploadedIn,
)
from proofs.hub.photos.models import Face, FileState, Photo, PhotoFile, PhotoNumber

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/known")
def known_files(body: KnownIn, db: Session = Depends(get_db)) -> list[KnownFile]:
    """Which of these hashes are already imported, in any event. The duplicate check."""
    rows = db.scalars(select(PhotoFile).where(PhotoFile.sha256.in_(body.sha256)))
    return [KnownFile(sha256=f.sha256, file_id=f.id, uploaded=f.state != FileState.pending) for f in rows]


@router.post("/photos")
def register_photo(
    meta: str = Form(),
    thumb: UploadFile = File(),
    large: UploadFile = File(),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
) -> Registered:
    data = PhotoIn.model_validate_json(meta)
    if not db.get(Event, data.event_id):
        raise HTTPException(404, "No such event")
    if known_files(KnownIn(sha256=[f.sha256 for f in data.files]), db):
        raise HTTPException(409, "Already imported")
    photo = Photo(
        event_id=data.event_id,
        stem=data.stem,
        captured_at=data.captured_at,
        camera=data.camera,
        serial=data.serial,
        camera_rating=data.camera_rating,
        rating=data.camera_rating,
        exposure=data.exposure,
        mean_luma=data.mean_luma,
        sharpness=data.sharpness,
        dhash=data.dhash,
        files=[
            PhotoFile(
                kind=f.kind,
                name=f.name,
                size=f.size,
                sha256=f.sha256,
                path=f.path,
                state=FileState.present if f.path else FileState.pending,
            )
            for f in data.files
        ],
        faces=[
            Face(x=f.box[0], y=f.box[1], w=f.box[2], h=f.box[3], score=f.score, embedding=f.embedding())
            for f in data.faces
        ],
        numbers=[PhotoNumber(number=n) for n in data.numbers],
    )
    db.add(photo)
    try:
        db.flush()
    except IntegrityError:  # two imports of the same file at once: the other one won
        db.rollback()
        raise HTTPException(409, "Already imported") from None
    previews.save(photo.id, thumb.file.read(), large.file.read())
    db.commit()
    return Registered(photo_id=photo.id, files=[RegisteredFile(id=f.id, sha256=f.sha256) for f in photo.files])


@router.post("/files/{file_id}/uploaded", status_code=204)
def mark_uploaded(file_id: int, body: UploadedIn, db: Session = Depends(get_db)) -> None:
    f = db.get(PhotoFile, file_id)
    if not f:
        raise HTTPException(404, "No such file")
    f.path, f.state = body.path, FileState.present
    db.commit()
