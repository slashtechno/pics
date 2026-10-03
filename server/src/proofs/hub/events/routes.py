import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from proofs.config import HubSettings
from proofs.copyparty import join
from proofs.hub.db import get_db
from proofs.hub.deps import Previews, get_copyparty, get_previews, get_settings
from proofs.hub.events.models import Event, new_share_token
from proofs.hub.photos.models import Decision, Photo
from proofs.hub.share.access import visible

router = APIRouter(prefix="/events", tags=["events"])


class EventIn(BaseModel):
    name: str
    date: date
    folder: str | None = Field(None, pattern=r"^[^/\\]+$")  # existing folder name in the photos volume (reindex)


class EventPatch(BaseModel):
    name: str | None = None
    link_active: bool | None = None
    gallery: bool | None = None
    watermark: bool | None = None
    reduce_downloads: bool | None = None


class EventOut(BaseModel):
    id: int
    name: str
    date: date
    folder: str
    link_active: bool
    gallery: bool
    watermark: bool
    reduce_downloads: bool
    share_url: str
    photo_count: int
    undecided_count: int
    shared_count: int


def get_event(event_id: int, db: Session = Depends(get_db)) -> Event:
    event = db.get(Event, event_id)
    if not event or event.is_canary:
        raise HTTPException(404, "No such event")
    return event


def _out(event: Event, db: Session, settings: HubSettings) -> EventOut:
    counts = dict(
        db.execute(
            select(Photo.decision, func.count()).where(Photo.event_id == event.id).group_by(Photo.decision)
        ).all()
    )
    shared = db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id, visible()))
    return EventOut(
        id=event.id,
        name=event.name,
        date=event.date,
        folder=event.folder,
        link_active=event.link_active,
        gallery=event.gallery,
        watermark=event.watermark,
        reduce_downloads=event.reduce_downloads,
        share_url=f"{settings.public_url.rstrip('/')}/e/{event.share_token}",
        photo_count=sum(counts.values()),
        undecided_count=counts.get(Decision.undecided, 0),
        shared_count=shared,
    )


@router.get("")
def list_events(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> list[EventOut]:
    events = db.scalars(select(Event).where(Event.is_canary.is_(False)).order_by(Event.date.desc(), Event.id.desc()))
    return [_out(e, db, settings) for e in events]


@router.post("")
def create_event(
    body: EventIn,
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
    copyparty=Depends(get_copyparty),
) -> EventOut:
    if body.folder:
        folder = join(copyparty.root, body.folder)
        if db.scalar(select(Event).where(Event.folder == folder)):
            raise HTTPException(409, "An event already uses that folder")
    else:
        # Folder names stay readable in copyparty: "2026-10-03 Championship game"
        base = f"{body.date.isoformat()} {re.sub(r'[^\w\- ]+', '', body.name).strip() or 'event'}"
        folder, n = join(copyparty.root, base), 2
        while db.scalar(select(Event).where(Event.folder == folder)):
            folder, n = join(copyparty.root, f"{base} {n}"), n + 1
    event = Event(name=body.name.strip(), date=body.date, folder=folder)
    db.add(event)
    db.commit()
    return _out(event, db, settings)


@router.get("/{event_id}")
def read_event(
    event: Event = Depends(get_event), db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> EventOut:
    return _out(event, db, settings)


@router.patch("/{event_id}")
def update_event(
    body: EventPatch,
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
) -> EventOut:
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(event, field, value)
    db.commit()
    return _out(event, db, settings)


@router.post("/{event_id}/rotate-link")
def rotate_share_link(
    event: Event = Depends(get_event), db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> EventOut:
    """New share URL; the old one stops working."""
    event.share_token = new_share_token()
    db.commit()
    return _out(event, db, settings)


@router.delete("/{event_id}", status_code=204)
def delete_event(
    event: Event = Depends(get_event), db: Session = Depends(get_db), previews: Previews = Depends(get_previews)
) -> None:
    """Forget the event here: its photos' rows and previews. Files on the NAS are not touched."""
    photo_ids = list(db.scalars(select(Photo.id).where(Photo.event_id == event.id)))
    db.delete(event)
    db.commit()
    previews.delete(photo_ids)
