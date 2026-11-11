"""Endpoints the importer calls. Owner auth (bearer token), like every non-public route."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pics.hub.deps import get_db, get_previews, get_sweeper
from pics.hub.events.deps import event_photos, get_event
from pics.hub.events.models import Event
from pics.hub.ingest.schemas import (
    Analysis,
    FaceIn,
    FileIn,
    KnownFile,
    KnownIn,
    PhotoIn,
    PresentFile,
    PresentPhoto,
    Registered,
    RegisteredFile,
    UploadedIn,
)
from pics.hub.photos.deps import get_live_photo
from pics.hub.photos.models import Face, FileState, Photo, PhotoFile, PhotoNumber
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.previews import Previews

router = APIRouter(prefix="/ingest", tags=["ingest"])


def _file_row(f: FileIn) -> PhotoFile:
    return PhotoFile(
        kind=f.kind, name=f.name, size=f.size, sha256=f.sha256, path=f.path,
        state=FileState.present if f.path else FileState.pending,
    )


def _face_row(f: FaceIn) -> Face:
    return Face(x=f.box[0], y=f.box[1], w=f.box[2], h=f.box[3], score=f.score, embedding=f.embedding())


def _parse_meta[T: BaseModel](model: type[T], meta: str) -> T:
    try:
        return model.model_validate_json(meta)
    except ValidationError as e:  # `meta` is a form field, so FastAPI can't validate it for us
        raise HTTPException(422, e.errors(include_url=False, include_context=False, include_input=False)) from None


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
    data = _parse_meta(PhotoIn, meta)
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
        faces=[_face_row(f) for f in data.faces],
        numbers=[PhotoNumber(number=n) for n in data.numbers],
    )
    db.add(photo)
    try:
        db.flush()
    except IntegrityError:  # two imports of the same file at once: the other one won
        db.rollback()
        raise HTTPException(409, "Already imported") from None
    previews.save(photo.id, thumb.file.read(), large.file.read(), data.preview_source)
    db.commit()
    return Registered(photo_id=photo.id, files=[RegisteredFile(id=f.id, sha256=f.sha256) for f in photo.files])


@router.get("/events/{event_id}/present")
def present_files(event: Event = Depends(get_event), db: Session = Depends(get_db)) -> list[PresentPhoto]:
    """Every photo of the event that has a file on the NAS (not pending, trashed or purged), with its paths."""
    out = []
    for photo in event_photos(db, event):
        files = [PresentFile(kind=f.kind, path=f.path) for f in photo.files if f.state == FileState.present and f.path]
        if files:
            out.append(PresentPhoto(photo_id=photo.id, stem=photo.stem, files=files))
    return out


@router.put("/photos/{photo_id}/analysis", status_code=204)
def replace_analysis(
    meta: str = Form(),
    thumb: UploadFile = File(),
    large: UploadFile = File(),
    photo: Photo = Depends(get_live_photo),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
) -> None:
    """Replace what was measured from the picture (faces, numbers, exposure, sharpness, previews). The owner's
    own state (decision, rating, shared, cover) and the photo's files stay as they are."""
    data = _parse_meta(Analysis, meta)
    photo.exposure, photo.mean_luma, photo.sharpness, photo.dhash = data.exposure, data.mean_luma, data.sharpness, data.dhash
    photo.faces = [_face_row(f) for f in data.faces]
    photo.numbers = [PhotoNumber(number=n) for n in data.numbers]
    previews.save(photo.id, thumb.file.read(), large.file.read(), data.preview_source)
    db.commit()


@router.post("/photos/{photo_id}/files")
def add_files(photo_id: int, files: list[FileIn], db: Session = Depends(get_db)) -> list[RegisteredFile]:
    """Files a pair gained after its photo was registered (e.g. a JPEG added to the source folder later).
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
def mark_uploaded(
    file_id: int, body: UploadedIn, db: Session = Depends(get_db), sweeper: PreviewSweeper = Depends(get_sweeper)
) -> None:
    f = db.get(PhotoFile, file_id)
    if not f or f.photo.event.deleted or f.photo.event.is_canary:
        raise HTTPException(404, "No such file")  # e.g. its pending row was dropped while uploading
    if f.state == FileState.present and f.path == body.path:
        return  # the importer retries; the report already stands
    if f.state not in (FileState.pending, FileState.present):
        raise HTTPException(409, "That file is in the trash or purged; a stale upload report can't bring it back")
    f.path, f.state, f.trash_path, f.trashed_at = body.path, FileState.present, None, None
    db.commit()
    sweeper.sweep({f.photo_id})  # a JPEG that arrives after its RAW becomes what the photo is seen through
