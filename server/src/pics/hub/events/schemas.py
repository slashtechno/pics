"""What the events routes accept and return."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.events.models import Event
from pics.hub.photos.covers import cover
from pics.hub.photos.models import Decision, Photo
from pics.hub.photos.order import Sort
from pics.hub.share.access import visible
from pics.hub.share.notice import MAX_NOTICE
from pics.hub.trash.plan import live_photo

EventName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]  # delete asks you to retype it


class EventIn(BaseModel):
    name: EventName
    date: date
    folder: str | None = Field(None, pattern=r"^[^/\\]+$")  # existing folder name in the photos volume (reindex)


class EventPatch(BaseModel):
    name: EventName | None = None
    visibility: Literal["private", "link", "discoverable"] | None = None
    address: str | None = None  # the one link; "" asks for a fresh random one
    aliases: str | None = None  # csv of addresses that still work; "" clears them all
    gallery: bool | None = None
    cover_photo_id: int | None = None  # a shared, unrejected photo of this event; 0 goes back to automatic
    watermark: bool | None = None
    hidden_mark: bool | None = None
    reduce_downloads: bool | None = None
    notice: str | None = Field(None, max_length=MAX_NOTICE)  # "" clears it under the gallery title
    sort: Sort | None = None  # the order a gallery opens in


class EventOut(BaseModel):
    id: int
    name: str
    date: date
    folder: str
    visibility: str
    address: str
    aliases: str
    gallery: bool
    cover_picked: bool  # `cover` is the owner's choice; false: the event picked its own newest
    cover: int | None  # the photo showing there now: the pick, else the newest one guests may see
    watermark: bool
    hidden_mark: bool
    reduce_downloads: bool
    notice: str  # the raw text you typed, for the editor; guests get it rendered (share/notice.py)
    sort: Sort
    share_url: str  # {public_url}/e/{address}: the one link to hand out, name or random string
    photo_count: int  # photos with a file still on the NAS: what the cull screen lists
    trashed_count: int  # photos with nothing left on it (rejected and applied): only a restore does anything to them
    undecided_count: int
    shared_count: int
    deleted: bool


def event_out(event: Event, db: Session, settings: HubSettings) -> EventOut:
    live = live_photo()
    counts = dict(
        db.execute(
            select(Photo.decision, func.count()).where(Photo.event_id == event.id, live).group_by(Photo.decision)
        ).all()
    )
    shared = db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id, live, visible()))
    trashed = db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id, ~live))
    picked = cover(db, event)
    return EventOut(
        id=event.id,
        name=event.name,
        date=event.date,
        folder=event.folder,
        visibility=event.visibility,
        address=event.address,
        aliases=event.aliases,
        gallery=event.gallery,
        cover_picked=picked.picked,
        cover=picked.photo.id if picked.photo else None,
        watermark=event.watermark,
        hidden_mark=event.hidden_mark,
        reduce_downloads=event.reduce_downloads,
        notice=event.notice,
        sort=event.sort,
        share_url=f"{settings.public_url.rstrip('/')}/e/{event.address}",
        photo_count=sum(counts.values()),
        trashed_count=trashed,
        undecided_count=counts.get(Decision.undecided, 0),
        shared_count=shared,
        deleted=event.deleted,
    )


class RestoredEventOut(EventOut):
    errors: list[str]  # files that couldn't come back; if any, the gallery stays deleted so you can retry
