"""The one place that decides what a stranger may see.

A stranger sees a photo only if all of these hold: the event's link is active, the owner shared that
photo, and it isn't rejected. They reach the event only through its share token and a photo only
through a signed photo token handed out by a search. Photo ids are sequential, so exposing them would
let anyone page through the whole event.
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


def public_event(db: Session, security: SecurityLog, ip: str, share_token: str) -> Event:
    event = db.scalar(select(Event).where(Event.share_token == share_token))
    if event and event.is_canary:
        security.record("canary_link", ip, f"token {share_token[:6]}...")
        raise HTTPException(404, NOT_FOUND)
    if not event or not event.link_active or event.deleted:
        security.record("bad_token", ip, "share link" if not event else "deleted or inactive link")
        raise HTTPException(404, NOT_FOUND)
    return event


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
