"""Make the NAS match the cull decisions, and empty the trash.

Applying moves files between the photos volume and the separate trash volume, both ways. Files leave
the trash for good after HUB_TRASH_DAYS, or when the owner empties it. See docs/storage.md.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.deps import get_db, get_previews, get_settings, get_storage, get_sweeper
from pics.hub.events.deps import event_photos, get_event
from pics.hub.events.models import Event
from pics.hub.photos.models import FileState, PhotoFile
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.previews import Previews
from pics.hub.settings.effective import effective
from pics.hub.trash.moves import execute_moves
from pics.hub.trash.plan import Plan, make_plan
from pics.hub.trash.purge import purge, trashed
from pics.storage import Storage

router = APIRouter(tags=["trash"])


class PlanOut(BaseModel):
    trash_count: int
    trash_bytes: int
    restore_count: int
    waiting: int  # still uploading


class Confirmed(BaseModel):
    # What the owner saw and confirmed. If it changed since, refuse rather than surprise.
    trash_count: int
    restore_count: int = 0


class ApplyOut(BaseModel):
    trashed: int
    restored: int
    errors: list[str]


class TrashOut(BaseModel):
    file_count: int
    bytes: int
    oldest_at: datetime | None
    grace_days: int
    purge_after: datetime | None  # when the oldest file goes for good; None if auto-purge is off


class EmptyIn(BaseModel):
    file_count: int


class EmptyOut(BaseModel):
    deleted: int
    errors: list[str]


def _plan(event: Event, db: Session, storage: Storage) -> Plan:
    return make_plan(event_photos(db, event), storage.root, storage.trash_root)


@router.get("/events/{event_id}/plan")
def show_plan(
    event: Event = Depends(get_event), db: Session = Depends(get_db), storage: Storage = Depends(get_storage)
) -> PlanOut:
    plan = _plan(event, db, storage)
    return PlanOut(
        trash_count=plan.trash_count,
        restore_count=plan.restore_count,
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
) -> ApplyOut:
    plan = _plan(event, db, storage)
    if (plan.trash_count, plan.restore_count) != (body.trash_count, body.restore_count):
        raise HTTPException(409, "The plan changed since you reviewed it. Review it again.")
    trashed_n, restored, errors = execute_moves(plan.moves, db, storage)
    sweeper.sweep()  # a photo's JPEG going to the trash (or coming back) changes what its previews are cut from
    return ApplyOut(trashed=trashed_n, restored=restored, errors=errors)


@router.get("/trash")
def trash_summary(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> TrashOut:
    count, size, oldest = db.execute(
        select(func.count(), func.coalesce(func.sum(PhotoFile.size), 0), func.min(PhotoFile.trashed_at)).where(
            PhotoFile.state == FileState.trashed
        )
    ).one()
    days = effective(db, settings).trash_days
    purge_after = oldest + timedelta(days=days) if oldest and days else None
    return TrashOut(file_count=count, bytes=size, oldest_at=oldest, grace_days=days, purge_after=purge_after)


@router.post("/trash/empty")
def empty_trash(
    body: EmptyIn,
    db: Session = Depends(get_db),
    storage: Storage = Depends(get_storage),
    previews: Previews = Depends(get_previews),
) -> EmptyOut:
    files = trashed(db)
    if len(files) != body.file_count:
        raise HTTPException(409, "The trash changed since you looked. Check it again.")
    deleted, errors = purge(db, storage, previews, files)
    return EmptyOut(deleted=deleted, errors=errors)
