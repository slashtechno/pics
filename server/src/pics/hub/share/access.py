"""The one place that decides what a stranger may see.

An event's `visibility` is one of:

- `private`: nothing is visible to anyone, in any way — even a valid link, even shared photos.
- `link`: only people holding the address see the shared photos. An event has exactly one address
  (Event.address): random when it was created, renameable to a name the owner picks, and anyone
  holding it gets in. It is guessable the moment it stops being the generated random string, which is
  the owner's trade to make. Addresses it used to have stay in Event.aliases and keep working, so a
  link already handed out doesn't die by accident; deleting an alias is how it is revoked.
- `discoverable`: exactly `link`, plus the event is listed on the home page (`/api/discoverable`).

Within a visible event, a stranger sees a photo only if the owner shared it and it isn't rejected.
Photo ids are sequential, so a photo is addressed only by a signed token from a search result.
"""

from fastapi import HTTPException
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session

from pics.hub.events.models import Event
from pics.hub.photos.models import Decision, Photo
from pics.hub.security.log import SecurityLog

PHOTO_TOKEN_DAYS = 7
NOT_FOUND = "This link doesn't work. Ask the photographer for a new one."


def visible() -> ColumnElement[bool]:
    """SQL filter for photos a stranger may see within an event."""
    return and_(Photo.shared.is_(True), Photo.decision != Decision.reject)


def may_a_guest_see(photo: Photo) -> bool:
    """`visible()` for a decision made in Python on a loaded photo. Keep the two in step: every answer
    to "may a guest see this" comes from this module, in one form or the other."""
    return bool(photo.shared) and photo.decision != Decision.reject


def public_event(db: Session, security: SecurityLog, ip: str, name: str) -> Event:
    """Resolve the URL's name to an event: its address, or any of its aliases. Both work for anything
    not private; only the home page listing cares about `discoverable`."""
    event = db.scalar(select(Event).where(Event.address == name)) or db.scalar(_event_by_alias(name))
    if event and event.is_canary:
        security.record("canary_link", ip, f"address {name[:6]}...")
        raise HTTPException(404, NOT_FOUND)
    if not event or event.deleted or event.visibility == "private":
        security.record("bad_token", ip, "share link" if not event else "deleted or private event")
        raise HTTPException(404, NOT_FOUND)
    return event


def _event_by_alias(name: str):
    """Alias lookup. The column is CSV, so it is wrapped in commas on both sides before matching:
    whole names only, never substrings. Uniqueness is enforced on write (hub/events/routes.py)."""
    return select(Event).where(func.instr("," + Event.aliases + ",", f",{name},") > 0)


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
