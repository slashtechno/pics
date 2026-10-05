"""Endpoints the importer calls. Owner auth (bearer token), like every non-public route."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pics.hub.deps import get_db, get_previews
from pics.hub.events.models import Event
from pics.hub.ingest.schemas import (
    FileIn,
    KnownFile,
    KnownIn,
    PhotoIn,
    Registered,
    RegisteredFile,
    UploadedIn,
)
from pics.hub.photos.models import Face, FileState, Photo, PhotoFile, PhotoNumber
from pics.hub.previews import Previews

router = APIRouter(prefix="/ingest", tags=["ingest"])


def _file_row(f: FileIn) -> PhotoFile:
    return PhotoFile(
        kind=f.kind, name=f.name, size=f.size, sha256=f.sha256, path=f.path,
        state=FileState.present if f.path else FileState.pending,
    )


@router.post("/known")
def known_files(body: KnownIn, db: Session = Depends(get_db)) -> list[KnownFile]:
    """Which of these hashes are already imported, in any event. The duplicate check."""
    rows = db.scalars(select(PhotoFile).where(PhotoFile.sha256.in_(body.sha256)))
    return [
        KnownFile(sha256=f.sha256, file_id=f.id, photo_id=f.photo_id, uploaded=f.state != FileState.pending)
        for f in rows
    ]


@router.post("/photos")
def register_photo(
    meta: str = Form(),
    thumb: UploadFile = File(),
    large: UploadFile = File(),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
) -> Registered:
    try:
        data = PhotoIn.model_validate_json(meta)
    except ValidationError as e:  # `meta` is a form field, so FastAPI can't validate it for us
        raise HTTPException(422, e.errors(include_url=False, include_context=False, include_input=False)) from None
    event = db.get(Event, data.event_id)
    if not event or event.deleted or event.is_canary:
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
        files=[_file_row(f) for f in data.files],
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


@router.post("/photos/{photo_id}/files")
def add_files(photo_id: int, files: list[FileIn], db: Session = Depends(get_db)) -> list[RegisteredFile]:
    """Files a pair gained after its photo was registered (e.g. a JPEG added to the card later).
    No faces or analysis: the photo already has them."""
    photo = db.get(Photo, photo_id)
    if not photo or photo.event.deleted or photo.event.is_canary:
        raise HTTPException(404, "No such photo")
    for f in files:
        if db.scalar(select(PhotoFile).where(PhotoFile.sha256 == f.sha256)):
            raise HTTPException(409, "Already imported")
        if photo.file(f.kind):
            raise HTTPException(409, f"This photo already has its {f.kind}")
    added = [_file_row(f) for f in files]
    photo.files += added
    try:
        db.flush()
    except IntegrityError:  # two imports racing: the other one won
        db.rollback()
        raise HTTPException(409, "Already imported") from None
    db.commit()
    return [RegisteredFile(id=f.id, sha256=f.sha256) for f in added]


@router.post("/files/{file_id}/uploaded", status_code=204)
def mark_uploaded(file_id: int, body: UploadedIn, db: Session = Depends(get_db)) -> None:
    f = db.get(PhotoFile, file_id)
    if not f or f.photo.event.deleted or f.photo.event.is_canary:
        raise HTTPException(404, "No such file")  # e.g. its pending row was dropped while uploading
    if f.state == FileState.present and f.path == body.path:
        return  # the importer retries; the report already stands
    if f.state not in (FileState.pending, FileState.present):
        raise HTTPException(409, "That file is in the trash or purged; a stale upload report can't bring it back")
    f.path, f.state, f.trash_path, f.trashed_at = body.path, FileState.present, None, None
    db.commit()
