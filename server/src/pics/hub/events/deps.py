"""Dependencies for routes that act on one event."""

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from pics.hub.deps import get_db
from pics.hub.events.models import Event
from pics.hub.photos.models import Photo


def get_event(event_id: int, db: Session = Depends(get_db)) -> Event:
    event = db.get(Event, event_id)
    if not event or event.is_canary or event.deleted:
        raise HTTPException(404, "No such event")
    return event


def event_photos(db: Session, event: Event) -> list[Photo]:
    return list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
