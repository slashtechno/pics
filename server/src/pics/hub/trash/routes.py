"""Make the NAS match the cull decisions, and empty the trash.

Applying moves files between the photos volume and the separate trash volume, both ways. Files leave
the trash for good after HUB_TRASH_DAYS, or when the owner empties it. See docs/storage.md.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from pics.config import HubSettings
from pics.copyparty import Copyparty, CopypartyError
from pics.hub.db import get_db
from pics.hub.deps import Previews, get_copyparty, get_previews, get_settings
from pics.hub.events.models import Event
from pics.hub.events.routes import get_event
from pics.hub.photos.models import FileState, Photo, PhotoFile
from pics.hub.settings_runtime import effective
from pics.hub.trash.plan import Plan, make_plan
from pics.hub.trash.purge import purge, trashed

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


def _plan(event: Event, db: Session, copyparty: Copyparty) -> Plan:
    photos = db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))).all()
    return make_plan(list(photos), copyparty.root, copyparty.trash_root)


@router.get("/events/{event_id}/plan")
def show_plan(
    event: Event = Depends(get_event), db: Session = Depends(get_db), copyparty: Copyparty = Depends(get_copyparty)
) -> PlanOut:
    plan = _plan(event, db, copyparty)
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
    copyparty: Copyparty = Depends(get_copyparty),
) -> ApplyOut:
    plan = _plan(event, db, copyparty)
    if (plan.trash_count, plan.restore_count) != (body.trash_count, body.restore_count):
        raise HTTPException(409, "The plan changed since you reviewed it. Review it again.")
    result = ApplyOut(trashed=0, restored=0, errors=[])
    for move in plan.moves:
        try:
            copyparty.move(move.src, move.dest)
        except CopypartyError as e:
            # A crash after the move but before the commit leaves the file at its destination already
            if not (copyparty.exists(move.dest) and not copyparty.exists(move.src)):
                result.errors.append(f"{move.name}: {e}")
                continue
        # Record each move as soon as it happens, so a crash mid-way leaves the DB truthful.
        f = db.get(PhotoFile, move.file_id)
        if move.to_trash:
            f.state, f.trash_path, f.trashed_at = FileState.trashed, move.dest, datetime.now()
            result.trashed += 1
        else:
            f.state, f.trash_path, f.trashed_at = FileState.present, None, None
            result.restored += 1
        db.commit()
    return result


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
    copyparty: Copyparty = Depends(get_copyparty),
    previews: Previews = Depends(get_previews),
) -> EmptyOut:
    files = trashed(db)
    if len(files) != body.file_count:
        raise HTTPException(409, "The trash changed since you looked. Check it again.")
    deleted, errors = purge(db, copyparty, previews, files)
    return EmptyOut(deleted=deleted, errors=errors)
