"""Deleting an event gallery into the trash volume, and bringing it back."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from pics.hub.deps import get_db, get_file_ops, get_storage, get_sweeper
from pics.hub.events.deps import event_photos, get_event
from pics.hub.events.models import Event
from pics.hub.photos.models import FileState, Photo, PhotoFile
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.trash.launch import OperationOut, launch
from pics.hub.trash.moves import execute_moves
from pics.hub.trash.ops import FileOps, Progress, Work
from pics.hub.trash.plan import Move, make_plan, trash_path
from pics.storage import Storage

router = APIRouter(prefix="/events", tags=["events"])


@router.delete("/{event_id}")
def delete_event(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    ops: FileOps = Depends(get_file_ops),
    confirmed: str = "",
) -> OperationOut:
    """Delete a whole event gallery: its files move to the trash volume now, restorably, and the
    hourly purge deletes them for good when their grace ends -- that purge also finishes the event
    (rows, previews, share link). The gallery is hidden from everyone starting at the delete.
    `confirmed` must spell the event's name. Safe to re-run after a crash at any step. Counts: `moved`, and
    `left` (files that couldn't move; if any, the gallery stays visible so you can retry, and every trashed file's grace starts over)."""

    def prepare() -> tuple[int, Work]:
        if not confirmed or confirmed != event.name:
            raise HTTPException(400, f"Type the event name (“{event.name}”) to confirm deleting it")
        photos = event_photos(db, event)
        pending = sum(1 for p in photos for f in p.files if f.state == FileState.pending)
        if pending:
            raise HTTPException(409, f"{pending} files are still uploading; let the import finish, then try again")
        moves = [
            Move(p.id, f.id, f.name, f.size, f.path, trash_path(f), True)
            for p in photos
            for f in p.files
            if f.state == FileState.present
        ]

        def work(db: Session, progress: Progress):
            moved, _, errors = execute_moves(moves, db, storage, progress.tick)
            # The grace is for the gallery as a whole, so files a failed earlier attempt trashed start over too:
            # otherwise the purge could take them while the rest of the gallery is still on show.
            db.execute(
                update(PhotoFile)
                .where(
                    PhotoFile.state == FileState.trashed,
                    PhotoFile.photo_id.in_(select(Photo.id).where(Photo.event_id == event.id)),
                )
                .values(trashed_at=datetime.now())
            )
            db.commit()
            # Fresh counts, not the snapshot: a concurrent upload could have flipped a pending file to present
            # after the census above. Only when every file now rests in the trash is the gallery "deleted".
            counts = dict(
                db.execute(
                    select(PhotoFile.state, func.count())
                    .join(Photo, PhotoFile.photo_id == Photo.id)
                    .where(Photo.event_id == event.id)
                    .group_by(PhotoFile.state)
                ).all()
            )
            left = counts.get(FileState.present, 0)
            if not left and not counts.get(FileState.pending):
                db.get(
                    Event, event.id
                ).deleted = True  # hidden from the owner's list and from every share link from here on
                db.commit()
            return {"moved": moved, "left": left}, errors

        return len(moves), work

    return launch(ops, "delete_event", event.id, prepare)


@router.post("/{event_id}/restore")
def restore_event(
    event_id: int,
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    sweeper: PreviewSweeper = Depends(get_sweeper),
    ops: FileOps = Depends(get_file_ops),
) -> OperationOut:
    """Undelete a gallery while its files still wait in the trash: the files its decisions say to
    keep come back out; rejected photos stay trashed (their grace started over when the gallery was deleted). The gallery stays deleted
    until every kept file is back. Counts: `restored`."""

    def prepare() -> tuple[int, Work]:
        event = db.get(Event, event_id)
        if not event or event.is_canary or not event.deleted:
            raise HTTPException(404, "No such deleted event")

        def to_restore(db: Session):
            return [m for m in make_plan(event_photos(db, db.get(Event, event_id))).moves if not m.to_trash]

        def work(db: Session, progress: Progress):
            try:
                _, restored, errors = execute_moves(to_restore(db), db, storage, progress.tick)
                if not to_restore(db):
                    db.get(Event, event_id).deleted = False
                    db.commit()
            finally:
                sweeper.sweep()
            return {"restored": restored}, errors

        return len(to_restore(db)), work

    return launch(ops, "restore_event", event_id, prepare)
