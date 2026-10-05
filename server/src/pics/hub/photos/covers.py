"""Which photo stands for an event, on the home page and on the dashboard."""

from sqlalchemy import select, true
from sqlalchemy.orm import Session

from pics.hub.events.models import Event
from pics.hub.photos.models import Photo
from pics.hub.share.access import visible


def cover_photo(db: Session, event: Event, guests: bool = False) -> Photo | None:
    """The owner's pick for this event, else its newest photo. `guests` narrows both to the photos a
    stranger may see, so a cover picked from an unshared or rejected photo falls back to a visible one
    instead of leaking the pick. A pick whose photo is gone (purged, or never in this event) is no
    pick: the column is not a foreign key, so nothing else enforces that."""
    allowed = visible() if guests else true()
    if event.cover_photo_id:
        picked = db.scalar(
            select(Photo).where(
                Photo.id == event.cover_photo_id, Photo.event_id == event.id, allowed
            ).limit(1)
        )
        if picked:
            return picked
    return db.scalar(
        select(Photo)
        .where(Photo.event_id == event.id, allowed)
        .order_by(Photo.captured_at.desc(), Photo.id.desc())
        .limit(1)
    )
