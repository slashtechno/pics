"""The one place that decides what a stranger may see.

An event's `visibility` is one of:

- `private`: nothing is visible to anyone, in any way — even a valid link, even shared photos.
- `link`: only people holding the share token (or QR) see the shared photos.
- `discoverable`: the link works AND the event is listed at `/api/share/discoverable` and reachable
  by its slug (Event.slug) or any slug alias (Event.slug_aliases) — no token needed to arrive.

Within a visible event, a stranger sees a photo only if the owner shared it and it isn't rejected.
Photo ids are sequential, so a photo is addressed only by a signed token from a search result.
"""

from fastapi import HTTPException
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.orm import Session

from pics.hub.events.models import Event
from pics.hub.photos.models import Decision, Photo
from pics.hub.security.log import SecurityLog

PHOTO_TOKEN_DAYS = 7
NOT_FOUND = "This link doesn't work. Ask the photographer for a new one."


def visible() -> ColumnElement[bool]:
    """SQL filter for photos a stranger may see within an event."""
    return and_(Photo.shared.is_(True), Photo.decision != Decision.reject)


def public_event(db: Session, security: SecurityLog, ip: str, name: str) -> Event:
    """Resolve the URL's name to an event. `name` is the share token, or — for discoverable events
    only — the slug or any of its aliases."""
    event = db.scalar(select(Event).where(Event.share_token == name))
    if not event:
        event = db.scalar(_event_by_name(name))
        if event and event.visibility != "discoverable":
            event = None  # slugs are public addresses only when the event is discoverable
    if event and event.is_canary:
        security.record("canary_link", ip, f"token {name[:6]}...")
        raise HTTPException(404, NOT_FOUND)
    if not event or event.deleted or event.visibility == "private":
        security.record("bad_token", ip, "share link" if not event else "deleted or private event")
        raise HTTPException(404, NOT_FOUND)
    return event


def _event_by_name(name: str):
    """Slug-or-alias lookup. Aliases are stored comma-wrapped (`",a,b,"`), so `contains` matches whole
    names only and can't collide with substrings; uniqueness is enforced on write."""
    return select(Event).where((Event.slug == name) | (Event.slug_aliases.contains(f",{name},")))


def _signer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt="share-photo")


def photo_token(secret: str, photo: Photo) -> str:
    return _signer(secret).dumps([photo.event_id, photo.id])


def public_photo(db: Session, security: SecurityLog, ip: str, secret: str, event: Event, token: str) -> Photo:
    try:
        event_id, photo_id = _signer(secret).loads(token, max_age=PHOTO_TOKEN_DAYS * 86400)
    except BadSignature:
        security.record("bad_token", ip, "photo link")
        raise HTTPException(404, "This photo link expired. Search again.") from None
    photo = db.get(Photo, photo_id)
    if (
        event_id != event.id
        or not photo
        or photo.event_id != event.id
        or not (photo.shared and photo.decision != Decision.reject)
    ):
        raise HTTPException(404, "Photo not found")
    return photo