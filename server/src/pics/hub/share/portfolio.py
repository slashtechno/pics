"""The public portfolio: the discoverable events and the owner's public profile, for the guest home page.

Both are public routes that need no event address, so they sit apart from the per-event routes in routes.py.
"""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.deps import get_db, get_settings
from pics.hub.events.models import Event
from pics.hub.photos.covers import cover_photo
from pics.hub.photos.models import Photo
from pics.hub.settings.effective import effective
from pics.hub.share import access
from pics.hub.share.access import visible


class DiscoverableEvent(BaseModel):
    """One row of the public portfolio at /: the guest pages load it without a token."""

    address: str
    name: str
    date: date
    photos: int
    cover: str | None  # signed photo token of the event's cover (hub/photos/covers.py), or none


discoverable_router = APIRouter(prefix="/discoverable", tags=["share"])


class PublicLink(BaseModel):
    text: str
    url: str  # empty: show the text without a link


class ProfileOut(BaseModel):
    """The owner's public identity, for the home page links. Nothing secret, and shown to guests only."""

    links: list[PublicLink]


profile_router = APIRouter(prefix="/profile", tags=["share"])


@profile_router.get("")
def public_profile(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> ProfileOut:
    return ProfileOut(links=[PublicLink(text=link.text, url=link.url) for link in effective(db, settings).links])


@discoverable_router.get("")
def discoverable_events(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> list[DiscoverableEvent]:
    """Events the owner set to discoverable, newest first. Only shared photos count — so an event with
    nothing shared is not listed at all: a stranger would land on an empty event. It appears as soon as
    one photo is shared."""
    rows = db.execute(
        select(Event, func.count(Photo.id))
        .outerjoin(Photo, and_(Photo.event_id == Event.id, visible()))
        .where(Event.visibility == "discoverable", Event.deleted.is_(False), Event.is_canary.is_(False))
        .group_by(Event.id)
        .order_by(Event.date.desc(), Event.id.desc())
    ).all()
    secret = settings.secret_key
    out = []
    for event, count in rows:
        if not count:
            continue  # discoverable with nothing shared yet: nothing to show, so nothing to offer
        cover = cover_photo(db, event)
        out.append(
            DiscoverableEvent(
                address=event.address, name=event.name, date=event.date, photos=count,
                cover=access.photo_token(secret, cover) if cover else None,
            )
        )
    return out
