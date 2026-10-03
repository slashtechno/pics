"""The one place that decides what a stranger may see.

A stranger gets an event only through its share token, and a photo only through a signed
photo token handed out by a search. Photo ids are sequential, so exposing them would let
anyone page through the whole event.
"""

from fastapi import HTTPException
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from proofs.hub.events.models import Event
from proofs.hub.photos.models import Decision, Photo

PHOTO_TOKEN_DAYS = 7


def public_event(db: Session, share_token: str) -> Event:
    event = db.scalar(select(Event).where(Event.share_token == share_token))
    if not event or not event.is_public:
        raise HTTPException(404, "This link doesn't work. Ask the photographer for a new one.")
    return event


def shareable(photo: Photo) -> bool:
    return photo.decision != Decision.reject


def _signer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt="share-photo")


def photo_token(secret: str, photo: Photo) -> str:
    return _signer(secret).dumps([photo.event_id, photo.id])


def public_photo(db: Session, secret: str, event: Event, token: str) -> Photo:
    try:
        event_id, photo_id = _signer(secret).loads(token, max_age=PHOTO_TOKEN_DAYS * 86400)
    except BadSignature:
        raise HTTPException(404, "This photo link expired. Search again.") from None
    photo = db.get(Photo, photo_id)
    if event_id != event.id or not photo or photo.event_id != event.id or not shareable(photo):
        raise HTTPException(404, "Photo not found")
    return photo
