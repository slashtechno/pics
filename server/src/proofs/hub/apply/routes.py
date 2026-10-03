"""Make the NAS match the cull decisions: move files into `_trash/` or back out of it.

Nothing here deletes. Emptying `_trash/` is done by hand in copyparty with the admin account.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from proofs.copyparty import Copyparty, CopypartyError
from proofs.hub.apply.plan import Plan, make_plan
from proofs.hub.db import get_db
from proofs.hub.deps import get_copyparty
from proofs.hub.events.models import Event
from proofs.hub.events.routes import get_event
from proofs.hub.photos.models import FileState, Photo, PhotoFile

router = APIRouter(prefix="/events/{event_id}", tags=["apply"])


class PlanOut(BaseModel):
    trash_count: int
    trash_bytes: int
    restore_count: int
    waiting: int  # still uploading
    trash_folder: str


class ApplyIn(BaseModel):
    # What the owner saw and confirmed. If the plan changed since, refuse rather than surprise.
    trash_count: int
    restore_count: int


class ApplyOut(BaseModel):
    trashed: int
    restored: int
    errors: list[str]


def _plan(event: Event, db: Session, copyparty: Copyparty) -> Plan:
    photos = db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))).all()
    return make_plan(list(photos), copyparty.root)


@router.get("/plan")
def show_plan(
    event: Event = Depends(get_event), db: Session = Depends(get_db), copyparty: Copyparty = Depends(get_copyparty)
) -> PlanOut:
    plan = _plan(event, db, copyparty)
    return PlanOut(
        trash_count=plan.trash_count,
        restore_count=plan.restore_count,
        waiting=plan.waiting,
        trash_bytes=sum(m.size for m in plan.moves if m.to_trash),
        trash_folder=f"{copyparty.root}/_trash",
    )


@router.post("/apply")
def apply_plan(
    body: ApplyIn,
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
            result.errors.append(f"{move.name}: {e}")
            continue
        # Record each move as soon as it happens, so a crash mid-way leaves the DB truthful.
        f = db.get(PhotoFile, move.file_id)
        if move.to_trash:
            f.state, f.trash_path = FileState.trashed, move.dest
            result.trashed += 1
        else:
            f.state, f.trash_path = FileState.present, None
            result.restored += 1
        db.commit()
    return result
