"""The events list and the one-event edits: create, read, rename, link and cover."""

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.deps import get_db, get_settings, get_storage
from pics.hub.events import pending
from pics.hub.events.deps import get_event
from pics.hub.events.links import set_links
from pics.hub.events.models import Event, new_address
from pics.hub.events.schemas import EventIn, EventOut, EventPatch, event_out
from pics.hub.photos.models import Photo
from pics.hub.settings.effective import effective
from pics.hub.share import hidden
from pics.hub.share.access import visible

router = APIRouter(prefix="/events", tags=["events"])


@router.get("")
def list_events(
    include_deleted: bool = False,
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
) -> list[EventOut]:
    where = Event.is_canary.is_(False)
    if not include_deleted:
        where = and_(where, Event.deleted.is_(False))  # deleted galleries sit in the trash; see them via ?include_deleted=
    events = db.scalars(select(Event).where(where).order_by(Event.date.desc(), Event.id.desc()))
    return [event_out(e, db, settings) for e in events]


@router.post("")
def create_event(
    body: EventIn,
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
    storage=Depends(get_storage),
) -> EventOut:
    if body.folder:
        folder = body.folder
        if db.scalar(select(Event).where(Event.folder == folder)):
            raise HTTPException(409, "An event already uses that folder")
    else:
        # Folder names stay readable in copyparty: "2026-10-03 Championship game"
        base = f"{body.date.isoformat()} {re.sub(r'[^\w\- ]+', '', body.name).strip() or 'event'}"
        folder, n = base, 2
        while db.scalar(select(Event).where(Event.folder == folder)):
            folder, n = f"{base} {n}", n + 1
    event = Event(name=body.name.strip(), date=body.date, folder=folder)
    db.add(event)
    db.commit()
    return event_out(event, db, settings)


@router.get("/{event_id}")
def read_event(
    event: Event = Depends(get_event), db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> EventOut:
    return event_out(event, db, settings)


def _set_cover(event: Event, db: Session, photo_id: int) -> None:
    """0 is the sentinel for automatic: exclude_none means a PATCH body can never carry a null."""
    picked = photo_id or None
    mine = select(Photo.id).where(Photo.id == picked, Photo.event_id == event.id)
    if picked and not db.scalar(mine):
        raise HTTPException(422, "That photo isn't in this event")
    if picked and not db.scalar(mine.where(visible())):
        raise HTTPException(422, "A cover has to be a photo guests can see — share it first")
    event.cover_photo_id = picked


@router.patch("/{event_id}")
def update_event(
    body: EventPatch,
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
) -> EventOut:
    patch = body.model_dump(exclude_none=True)
    if patch.get("hidden_mark"):
        hidden.payload_for(effective(db, settings).artist)  # refuse now, not at the first download
    links = {k: patch.pop(k) for k in ("address", "aliases") if k in patch}
    if links:
        set_links(event, db, links)
    if "cover_photo_id" in patch:
        _set_cover(event, db, patch.pop("cover_photo_id"))
    for field, value in patch.items():  # what is left is plain columns
        setattr(event, field, value)
    db.commit()
    return event_out(event, db, settings)


@router.post("/{event_id}/new-address")
def new_random_address(
    event: Event = Depends(get_event), db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> EventOut:
    """Hand the event a fresh random address. The old one keeps working as an alias: delete that alias
    (a PATCH) to lock it out. Nothing is lost by pressing this, which is the point."""
    event.aliases = ",".join(sorted(event.alias_set() | {event.address}))
    event.address = new_address()
    db.commit()
    return event_out(event, db, settings)


router.include_router(pending.router)
