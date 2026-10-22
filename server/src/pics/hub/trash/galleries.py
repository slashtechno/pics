"""Deleting an event gallery into the trash volume, and bringing it back."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.deps import get_db, get_settings, get_storage, get_sweeper
from pics.hub.events.deps import event_photos, get_event
from pics.hub.events.models import Event
from pics.hub.events.schemas import RestoredEventOut, event_out
from pics.hub.photos.models import FileState, Photo, PhotoFile
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.trash.moves import execute_moves
from pics.hub.trash.plan import Move, make_plan, trash_path
from pics.storage import Storage

router = APIRouter(prefix="/events", tags=["events"])


class DeletedEventOut(BaseModel):
    moved: int  # files moved into the trash volume; restorable until the purge
    left: int  # files that couldn't be moved; if any, the gallery stays visible so you can retry
    errors: list[str]


@router.delete("/{event_id}")
def delete_event(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    confirmed: str = "",
) -> DeletedEventOut:
    """Delete a whole event gallery: its files move to the trash volume now, restorably, and the
    hourly purge deletes them for good when their grace ends -- that purge also finishes the event
    (rows, previews, share link). The gallery is hidden from everyone starting at the delete.
    `confirmed` must spell the event's name. Safe to re-run after a crash at any step."""
    if not confirmed or confirmed != event.name:
        raise HTTPException(400, f'Type the event name (“{event.name}”) to confirm deleting it')
    photos = event_photos(db, event)
    pending = sum(1 for p in photos for f in p.files if f.state == FileState.pending)
    if pending:
        raise HTTPException(409, f"{pending} files are still uploading; let the import finish, then try again")
    moves = [
        Move(f.id, f.name, f.size, f.path, trash_path(storage.root, storage.trash_root, f), True)
        for p in photos
        for f in p.files
        if f.state == FileState.present
    ]
    moved, _, errors = execute_moves(moves, db, storage)
    # Fresh counts, not the snapshot: a concurrent upload could have flipped a pending file to present
    # after the census above. Only when every file now rests in the trash is the gallery "deleted".
    counts = {
        state: n
        for state, n in db.execute(
            select(PhotoFile.state, func.count())
            .join(Photo, PhotoFile.photo_id == Photo.id)
            .where(Photo.event_id == event.id)
            .group_by(PhotoFile.state)
        ).all()
    }
    left = counts.get(FileState.present, 0)
    if not left and not counts.get(FileState.pending):
        event.deleted = True  # hidden from the owner's list and from every share link from here on
        db.commit()
    return DeletedEventOut(moved=moved, left=left, errors=errors)


@router.post("/{event_id}/restore")
def restore_event(
    event_id: int,
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    settings: HubSettings = Depends(get_settings),
    sweeper: PreviewSweeper = Depends(get_sweeper),
) -> RestoredEventOut:
    """Undelete a gallery while its files still wait in the trash: the files its decisions say to
    keep come back out; rejected photos stay trashed on their own schedule. The gallery stays deleted
    until every kept file is back."""
    event = db.get(Event, event_id)
    if not event or event.is_canary or not event.deleted:
        raise HTTPException(404, "No such deleted event")
    photos = event_photos(db, event)

    def to_restore():
        return [m for m in make_plan(photos, storage.root, storage.trash_root).moves if not m.to_trash]

    _, _, errors = execute_moves(to_restore(), db, storage)
    if not to_restore():
        event.deleted = False
        db.commit()
    sweeper.sweep()
    return RestoredEventOut(**event_out(event, db, settings).model_dump(), errors=errors)
