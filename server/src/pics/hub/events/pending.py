"""Forgetting an event's unfinished uploads: a forecast first, then the drop."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pics.hub.deps import get_db, get_previews, get_storage
from pics.hub.events.deps import event_photos, get_event
from pics.hub.events.models import Event
from pics.hub.photos.models import FileState, Photo, PhotoFile
from pics.hub.previews import Previews
from pics.storage import Storage

router = APIRouter(prefix="/{event_id}/pending")


class PendingForecast(BaseModel):
    """What Forget the unfinished uploads will do, asked before doing it. Lookup in the event's own
    folders first: a "pending" file whose bytes did arrive there is adopted as present, never
    forgotten. (A copy still sitting in `_incoming` is the importer's: mid-flight, or swept.)"""

    arrived: int  # uploads on the NAS (marked uploaded now, not forgotten)
    forgotten: int  # uploads not on the NAS: forgotten, and their pending rows dropped
    doomed: list[str]  # photos whose every file is forgotten: they go, entirely, with previews


class DroppedPending(BaseModel):
    adopted: int  # uploads that turned out to be on the NAS: marked present
    dropped_files: int  # uploads that never arrived and are now forgotten
    dropped_photos: int  # photos left with no file at all
    event_gone: bool  # nothing was left, so the event's row went too


def _pending_by_arrival(
    event: Event, photos: list[Photo], storage: Storage
) -> tuple[list[PhotoFile], dict[int, str]]:
    """The event's pending files, split by whether their bytes are in the event's folders. "Pending"
    means only "not yet marked": a crash between an upload and its mark leaves a file both present
    and pending. Lookup by (name, size) anywhere in those folders — the importer's clash renames and
    sub-folders both make exact paths unreliable. A file still in `_incoming` is not counted: either
    the importer owns it (it will finish the move and the mark) or the sweep takes it as junk."""
    pending = [f for p in photos for f in p.files if f.state == FileState.pending]
    on_nas = {}
    for path, size in storage.walk(storage.at(event.folder)):
        on_nas.setdefault((Path(path).name, size), storage.relative(path))
    arrived = {}
    for f in pending:
        path = on_nas.get((f.name, f.size))
        if path:
            arrived[f.id] = path
    return pending, arrived


def _left_with_files(p: Photo, arrived: dict[int, str]) -> bool:
    """Whether the forget leaves this photo with any file row at all: arrived pending files become
    present, everything present/trashed just stays, so only a photo whose every row is a forgotten
    pending file goes away."""
    rows = [f for f in p.files if f.state != FileState.deleted]
    return any(f.id in arrived or f.state in (FileState.present, FileState.trashed) for f in rows)


@router.get("")
def forecast_pending(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
) -> PendingForecast:
    """What Forget the unfinished uploads will do: `arrived` files are adopted, `forgotten` are
    dropped, and `doomed` lists the photos that would be left with no files at all (names, so the
    owner consents knowingly)."""
    photos = event_photos(db, event)
    pending, arrived = _pending_by_arrival(event, photos, storage)
    if not pending:
        raise HTTPException(404, "No unfinished uploads in this event")
    doomed = [p.stem for p in photos if not _left_with_files(p, arrived)]
    return PendingForecast(arrived=len(arrived), forgotten=len(pending) - len(arrived), doomed=doomed)


@router.delete("")
def drop_pending_uploads(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
    storage: Storage = Depends(get_storage),
) -> DroppedPending:
    """Forget an import that was stopped or crashed and won't be resumed. First, pending files whose
    bytes DID reach the NAS are adopted as present (a crash can land between an upload and its
    mark); then the genuinely-never-arrived rows are forgotten; a photo left with no files goes,
    with its previews, along with an event left empty. Safe to run while an import is still
    uploading: in-flight files are either already on the NAS (adopted) or genuinely absent (and if
    one lands later, the importer reports its mark landing in a gone row)."""
    photos = event_photos(db, event)
    pending, arrived = _pending_by_arrival(event, photos, storage)
    if not pending:
        raise HTTPException(404, "No unfinished uploads in this event")
    out = DroppedPending(adopted=len(arrived), dropped_files=0, dropped_photos=0, event_gone=False)
    for f in pending:
        if f.id in arrived:
            f.path, f.state = arrived[f.id], FileState.present  # adopted: it was there all along
        else:
            db.delete(f)  # the hash dies with the row: that file would be re-imported like any new file
            out.dropped_files += 1
    db.commit()
    gone_previews = []
    for p in photos:
        db.refresh(p)
        if not [f for f in p.files if f.state != FileState.deleted]:
            gone_previews.append(p.id)
            db.delete(p)
            out.dropped_photos += 1
    db.commit()
    previews.delete(gone_previews)
    if not db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id)):
        db.delete(event)
        db.commit()
        out.event_gone = True
    return out
