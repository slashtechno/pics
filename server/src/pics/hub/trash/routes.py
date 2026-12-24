"""Make the NAS match the cull decisions, and empty the trash.

Applying moves files between the photos volume and the separate trash volume, both ways. Files leave
the trash for good after HUB_TRASH_DAYS, or when the owner empties it. See docs/storage.md.
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.clock import UtcTime
from pics.hub.deps import get_db, get_file_ops, get_previews, get_settings, get_storage, get_sweeper
from pics.hub.events.deps import event_photos, get_event
from pics.hub.events.models import Event
from pics.hub.photos.models import PhotoFile
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.previews import Previews
from pics.hub.settings.effective import effective
from pics.hub.trash.launch import OperationOut, launch, operation_out
from pics.hub.trash.moves import execute_moves
from pics.hub.trash.ops import FileOps, Progress, Work
from pics.hub.trash.plan import make_plan, token_of
from pics.hub.trash.purge import forget_finished_galleries, purge, trashed
from pics.storage import Storage

router = APIRouter(tags=["trash"])


class PlanOut(BaseModel):
    trash_count: int
    trash_bytes: int
    restore_count: int
    restoring: list[int]  # ids of the photos those files belong to
    token: str  # which files move which way; send it back with the confirmation
    waiting: int  # still uploading


class Confirmed(BaseModel):
    """What the owner saw and confirmed. If it changed since, refuse rather than surprise."""

    token: str  # from the plan or the trash summary the owner saw


class TrashOut(BaseModel):
    file_count: int
    bytes: int
    token: str  # which files these are; send it back with the confirmation
    oldest_at: UtcTime | None
    grace_days: int
    purge_after: UtcTime | None  # when the oldest file goes for good; None if auto-purge is off


def _trash_token(files: list[PhotoFile]) -> str:
    return token_of(str(f.id) for f in files)


@router.get("/events/{event_id}/plan")
def show_plan(event: Event = Depends(get_event), db: Session = Depends(get_db)) -> PlanOut:
    plan = make_plan(event_photos(db, event))
    return PlanOut(
        trash_count=plan.trash_count,
        restore_count=plan.restore_count,
        restoring=plan.restoring,
        token=plan.token,
        waiting=plan.waiting,
        trash_bytes=sum(m.size for m in plan.moves if m.to_trash),
    )


@router.post("/events/{event_id}/apply")
def apply_plan(
    body: Confirmed,
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    sweeper: PreviewSweeper = Depends(get_sweeper),
    ops: FileOps = Depends(get_file_ops),
) -> OperationOut:
    def prepare() -> tuple[int, Work]:
        plan = make_plan(event_photos(db, event))
        if body.token != plan.token:
            raise HTTPException(409, "The plan changed since you reviewed it. Review it again.")

        def work(db: Session, progress: Progress):
            try:
                trashed_n, restored, errors = execute_moves(plan.moves, db, storage, progress.tick)
            finally:
                sweeper.sweep()  # a photo's JPEG going to the trash (or coming back) changes what its previews are cut from
            return {"trashed": trashed_n, "restored": restored}, errors

        return len(plan.moves), work

    return launch(ops, "apply", event.id, prepare)


@router.get("/file-ops")
def current_operation(ops: FileOps = Depends(get_file_ops)) -> OperationOut | None:
    """The running file operation, else the last one to finish (until the hub restarts). The web polls this."""
    op = ops.current()
    return operation_out(op) if op else None


@router.get("/trash")
def trash_summary(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> TrashOut:
    files = trashed(db)
    oldest = min((f.trashed_at for f in files), default=None)
    days = effective(db, settings).trash_days
    purge_after = oldest + timedelta(days=days) if oldest and days else None
    return TrashOut(
        file_count=len(files),
        bytes=sum(f.size for f in files),
        token=_trash_token(files),
        oldest_at=oldest,
        grace_days=days,
        purge_after=purge_after,
    )


@router.post("/trash/empty")
def empty_trash(
    body: Confirmed,
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    previews: Previews = Depends(get_previews),
    ops: FileOps = Depends(get_file_ops),
) -> OperationOut:
    def prepare() -> tuple[int, Work]:
        files = trashed(db)
        if body.token != _trash_token(files):
            raise HTTPException(409, "The trash changed since you looked. Check it again.")

        def work(db: Session, progress: Progress):
            deleted, errors = purge(db, storage, previews, trashed(db), progress.tick)
            forget_finished_galleries(db, previews)  # a deleted gallery with nothing left to restore is over, not "waiting"
            return {"deleted": deleted}, errors

        return len(files), work

    return launch(ops, "empty_trash", None, prepare)
