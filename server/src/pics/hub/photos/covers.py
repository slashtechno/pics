"""Which photo stands for an event: the owner's pick if guests may see it, else the newest photo they
may see, else none. Rule and its other two enforcement points: AGENTS.md.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from pics.hub.events.models import Event
from pics.hub.photos.models import Photo
from pics.hub.share.access import visible


def cover_photo(db: Session, event: Event) -> Photo | None:
    """The event's cover. The pick is re-checked here because `cover_photo_id` is not a foreign key."""
    if event.cover_photo_id:
        picked = db.scalar(
            select(Photo)
            .where(Photo.id == event.cover_photo_id, Photo.event_id == event.id, visible())
            .limit(1)
        )
        if picked:
            return picked
    return db.scalar(
        select(Photo)
        .where(Photo.event_id == event.id, visible())
        .order_by(Photo.captured_at.desc(), Photo.id.desc())
        .limit(1)
    )
