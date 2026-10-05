"""Which photo stands for an event, on the home page and on the dashboard.

One rule, one picture, the same for everyone: **an event's cover is a photo guests may see.** The
owner's pick if it still is one, else the event's newest such photo, else none at all (an event with
nothing shared yet has no cover, on either surface). Three places keep that true, and they are the
only places that may: this function, which answers the question; `events/routes.py`, which refuses to
set a cover guests couldn't see; and `photos/routes.py`, which hands the choice back to the event when
a cover stops being shared or is rejected.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from pics.hub.events.models import Event
from pics.hub.photos.models import Photo
from pics.hub.share.access import visible


def cover_photo(db: Session, event: Event) -> Photo | None:
    """The event's cover: the owner's pick, or its newest photo a guest may see, or nothing.

    A pick whose photo is gone (purged, or never in this event) is no pick — the column is not a
    foreign key, so nothing else enforces that — and it is filtered through the visibility law anyway,
    so a pick that slipped past the two write paths falls back rather than leaking."""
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
