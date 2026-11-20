"""Forgetting an event's unfinished uploads: a forecast first, then the drop."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pics.hub.deps import get_db, get_previews, get_storage, get_sweeper
from pics.hub.events.deps import event_photos, get_event
from pics.hub.events.models import Event
from pics.hub.photos.models import Decision, FileState, Photo, PhotoFile
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.previews import Previews
from pics.hub.trash.purge import retire_purged_photos
from pics.storage import Storage

router = APIRouter(prefix="/{event_id}/pending")


class PendingForecast(BaseModel):
    """What Forget the unfinished uploads will do, asked before doing it. Lookup in the event's own
    folders first: a "pending" file whose bytes did arrive there is adopted as present, never
    forgotten. (A copy still sitting in `_incoming` is the importer's: mid-flight, or swept.)"""

    arrived: int  # uploads on the NAS (marked uploaded now, not forgotten)
    forgotten: int  # uploads not on the NAS: forgotten, and their pending rows dropped
    doomed: list[str]  # photos whose every file is forgotten: they go, entirely, with previews
    reset: list[str]  # photos that stay but decided to keep a file that is forgotten: back to undecided


class DroppedPending(BaseModel):
    adopted: int  # uploads that turned out to be on the NAS: marked present
    dropped_files: int  # uploads that never arrived and are now forgotten
    dropped_photos: int  # photos left with no file at all
    reset_decisions: int  # photos that stay but whose "keep" decision named a forgotten file: back to undecided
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
    # One NAS file is one row's: two cameras' same-named, same-sized files must not both claim it
    taken = {f.path for p in photos for f in p.files if f.state == FileState.present}
    arrived = {}
    for f in pending:
        path = on_nas.get((f.name, f.size))
        if path and path not in taken:
            arrived[f.id] = path
            taken.add(path)
    return pending, arrived


def _kept_files(p: Photo, arrived: dict[int, str]) -> list[PhotoFile]:
    """The photo's file rows after the forget: arrived pending files become present, everything
    present/trashed just stays, and a forgotten pending file is gone."""
    return [f for f in p.files if f.id in arrived or f.state in (FileState.present, FileState.trashed)]


def _left_with_files(p: Photo, arrived: dict[int, str]) -> bool:
    """Whether the forget leaves this photo with any file row at all: only a photo whose every row is a
    forgotten pending file goes away."""
    return bool(_kept_files(p, arrived))


def _decision_loses_its_file(p: Photo, arrived: dict[int, str]) -> bool:
    """A photo that stays but decided to keep only a file that is forgotten (JPEG only, and the JPEG never
    arrived). Left alone it would keep nothing, and the plan would skip it for good while the badge still
    said "JPEG only"; so its decision goes back to undecided."""
    kinds = {f.kind for f in _kept_files(p, arrived)}
    wanted = {Decision.keep_jpeg: "jpeg", Decision.keep_raw: "raw"}.get(p.decision)
    return bool(kinds) and wanted is not None and wanted not in kinds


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
    reset = [p.stem for p in photos if _decision_loses_its_file(p, arrived)]
    return PendingForecast(arrived=len(arrived), forgotten=len(pending) - len(arrived), doomed=doomed, reset=reset)


@router.delete("")
def drop_pending_uploads(
    arrived: int,
    forgotten: int,
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
    storage: Storage = Depends(get_storage),
    sweeper: PreviewSweeper = Depends(get_sweeper),
) -> DroppedPending:
    """Forget an import that was stopped or crashed and won't be resumed. First, pending files whose
    bytes DID reach the NAS are adopted as present (a crash can land between an upload and its
    mark); then the genuinely-never-arrived rows are forgotten; a photo left with no files goes,
    with its previews, along with an event left empty. Safe to run while an import is still
    uploading: in-flight files are either already on the NAS (adopted) or genuinely absent (and if
    one lands later, the importer reports its mark landing in a gone row)."""
    photos = event_photos(db, event)
    pending, found = _pending_by_arrival(event, photos, storage)
    if not pending:
        raise HTTPException(404, "No unfinished uploads in this event")
    if (len(found), len(pending) - len(found)) != (arrived, forgotten):
        raise HTTPException(409, "The uploads changed since you looked. Check them again.")  # as apply and empty trash do
    out = DroppedPending(adopted=len(found), dropped_files=0, dropped_photos=0, reset_decisions=0, event_gone=False)
    for p in photos:
        if _decision_loses_its_file(p, found):
            p.decision = Decision.undecided
            out.reset_decisions += 1
    adopted_photos = {f.photo_id for f in pending if f.id in found}
    for f in pending:
        if f.id in found:
            f.path, f.state = found[f.id], FileState.present  # adopted: it was there all along
        else:
            db.delete(f)  # the hash dies with the row: that file would be re-imported like any new file
            out.dropped_files += 1
    db.commit()
    for p in photos:
        db.refresh(p)
        out.dropped_photos += all(f.state == FileState.deleted for f in p.files)
    # Photos left with nothing: their hashes are kept, then they go. Done by the one cleanup the purge also runs, so a
    # crash between the commit above and here is finished by the next purge, not left as photos without files.
    retire_purged_photos(db, previews)
    sweeper.sweep(adopted_photos)  # an adopted JPEG may now be what the photo is seen through
    if not db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id)):
        db.delete(event)
        db.commit()
        out.event_gone = True
    return out
