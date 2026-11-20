"""Which photo stands for an event: the owner's pick if guests may see it, else the newest photo they
may see, else none. Rule and its other two enforcement points: AGENTS.md.
"""

from collections.abc import Collection
from typing import NamedTuple

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from pics.hub.events.models import Event
from pics.hub.photos.models import Photo
from pics.hub.share.access import visible


class Cover(NamedTuple):
    photo: Photo | None
    picked: bool  # the owner chose it, and guests may still see it; False: the event's own newest


def clear_pick_of(db: Session, photo_ids: Collection[int]) -> None:
    """Hand the cover back to the event for any event that picked one of these photos, because they are going
    away. `cover_photo_id` is not a foreign key, and an id can be reused. The caller commits."""
    db.execute(update(Event).where(Event.cover_photo_id.in_(photo_ids)).values(cover_photo_id=None))


def cover(db: Session, event: Event) -> Cover:
    """The event's cover. The pick is re-checked here because `cover_photo_id` is not a foreign key, so a
    stored id that no longer qualifies reads as "automatic", and `picked` says so for the web."""
    if event.cover_photo_id:
        picked = db.scalar(
            select(Photo)
            .where(Photo.id == event.cover_photo_id, Photo.event_id == event.id, visible())
            .limit(1)
        )
        if picked:
            return Cover(picked, True)
    newest = db.scalar(
        select(Photo)
        .where(Photo.event_id == event.id, visible())
        .order_by(Photo.captured_at.desc(), Photo.id.desc())
        .limit(1)
    )
    return Cover(newest, False)
