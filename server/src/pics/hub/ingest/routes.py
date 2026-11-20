"""Endpoints the importer calls. Owner auth (bearer token), like every non-public route."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select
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
from pics.hub.photos.models import Decision, Face, FileState, Photo, PhotoFile, PhotoNumber, PurgedFile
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
    """Which of these hashes are already imported, in any event, or were and have since been purged. The duplicate check."""
    rows = list(db.scalars(select(PhotoFile).where(PhotoFile.sha256.in_(body.sha256))))
    known = [
        KnownFile(
            sha256=f.sha256,
            file_id=f.id,
            photo_id=f.photo_id,
            uploaded=f.state != FileState.pending,
            purged=f.state == FileState.deleted,
        )
        for f in rows
    ]
    kept = db.scalars(select(PurgedFile.sha256).where(PurgedFile.sha256.in_(set(body.sha256) - {f.sha256 for f in rows})))
    return known + [KnownFile(sha256=h, file_id=None, photo_id=None, uploaded=True, purged=True) for h in kept]


def _refuse_duplicates(db: Session, hashes: list[str], reimport: bool, keep: Photo | None = None) -> set[str]:
    """409 for a file already imported. A purged one is a duplicate too, unless `reimport` asks for it back: then its
    leftovers (the hash, and the deleted row of another photo) go in this same transaction. `keep`'s own deleted rows
    stay, for the caller to reuse. Returns the hashes that were purged and are coming back."""
    known = known_files(KnownIn(sha256=hashes), db)
    if any(not k.purged for k in known) or (known and not reimport):
        raise HTTPException(409, "Already imported")
    brought_back = {k.sha256 for k in known}
    if brought_back:
        db.execute(delete(PurgedFile).where(PurgedFile.sha256.in_(brought_back)))
        stale = delete(PhotoFile).where(PhotoFile.sha256.in_(brought_back), PhotoFile.state == FileState.deleted)
        db.execute(stale.where(PhotoFile.photo_id != keep.id) if keep else stale)
    return brought_back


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
    _refuse_duplicates(db, [f.sha256 for f in data.files], data.reimport)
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
def add_files(
    photo_id: int, files: list[FileIn], reimport: bool = False, db: Session = Depends(get_db)
) -> list[RegisteredFile]:
    """Files a pair gained after its photo was registered (e.g. a JPEG added to the source folder later).
    No faces or analysis: the photo already has them. `reimport` brings back a file of this photo that was purged:
    its row is reused. If the photo had decided to keep only the other kind, it is undecided again, or the next
    apply would send the file straight back to the trash (reported as `decision_reset`)."""
    photo = db.get(Photo, photo_id)
    if not photo or photo.event.deleted or photo.event.is_canary:
        raise HTTPException(404, "No such photo")
    for f in files:
        if photo.file(f.kind):
            raise HTTPException(409, f"This photo already has its {f.kind}")
    brought_back = _refuse_duplicates(db, [f.sha256 for f in files], reimport, keep=photo)
    revived = {f.sha256: f for f in photo.files if f.state == FileState.deleted}
    added = []
    for f in files:
        row = revived.get(f.sha256)
        if row:  # the purged row of this very photo: give it back its life instead of a second row with the same hash
            row.name, row.size, row.path, row.trash_path, row.trashed_at = f.name, f.size, f.path, None, None
            row.state = FileState.present if f.path else FileState.pending
            added.append(row)
        else:
            added.append(_file_row(f))
    wanted = {Decision.keep_jpeg: "jpeg", Decision.keep_raw: "raw"}.get(photo.decision)
    reset = wanted is not None and any(f.kind != wanted for f in files if f.sha256 in brought_back)
    if reset:
        photo.decision = Decision.undecided
    photo.files += [row for row in added if row not in photo.files]
    try:
        db.flush()
    except IntegrityError:  # two imports racing: the other one won
        db.rollback()
        raise HTTPException(409, "Already imported") from None
    db.commit()
    return [RegisteredFile(id=f.id, sha256=f.sha256, decision_reset=reset) for f in added]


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
