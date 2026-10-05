"""What the events routes accept and return."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.events.models import Event
from pics.hub.photos.covers import cover_photo
from pics.hub.photos.models import Decision, Photo
from pics.hub.photos.order import Sort
from pics.hub.share.access import visible
from pics.hub.share.notice import MAX_NOTICE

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
    watermark_website: bool | None = None
    watermark_instagram: bool | None = None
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
    cover_photo_id: int | None  # the photo the owner picked; null: the event picks its own
    cover: int | None  # the photo showing there now: the pick, else the newest one guests may see
    watermark: bool
    watermark_website: bool
    watermark_instagram: bool
    hidden_mark: bool
    reduce_downloads: bool
    notice: str  # the raw text you typed, for the editor; guests get it rendered (share/notice.py)
    sort: Sort
    share_url: str  # {public_url}/e/{address}: the one link to hand out, name or random string
    photo_count: int
    undecided_count: int
    shared_count: int
    deleted: bool


def event_out(event: Event, db: Session, settings: HubSettings) -> EventOut:
    counts = dict(
        db.execute(
            select(Photo.decision, func.count()).where(Photo.event_id == event.id).group_by(Photo.decision)
        ).all()
    )
    shared = db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id, visible()))
    cover = cover_photo(db, event)
    return EventOut(
        id=event.id,
        name=event.name,
        date=event.date,
        folder=event.folder,
        visibility=event.visibility,
        address=event.address,
        aliases=event.aliases,
        gallery=event.gallery,
        cover_photo_id=event.cover_photo_id,
        cover=cover.id if cover else None,
        watermark=event.watermark,
        watermark_website=event.watermark_website,
        watermark_instagram=event.watermark_instagram,
        hidden_mark=event.hidden_mark,
        reduce_downloads=event.reduce_downloads,
        notice=event.notice,
        sort=event.sort,
        share_url=f"{settings.public_url.rstrip('/')}/e/{event.address}",
        photo_count=sum(counts.values()),
        undecided_count=counts.get(Decision.undecided, 0),
        shared_count=shared,
        deleted=event.deleted,
    )


class RestoredEventOut(EventOut):
    errors: list[str]  # files that couldn't come back; if any, the gallery stays deleted so you can retry
