from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pics.hub.deps import get_db
from pics.hub.events.deps import get_event
from pics.hub.events.models import Event
from pics.hub.photos.models import Photo
from pics.hub.stats.log import BREAKDOWNS, COUNTED
from pics.hub.stats.models import Stat

router = APIRouter(prefix="/events/{event_id}/stats", tags=["stats"])
TOP = 10  # photos, and labels per breakdown, the panel shows


class Counts(BaseModel):
    visits: int
    searches: int
    views: int
    downloads: int


class DayCounts(Counts):
    day: date


class TopPhoto(BaseModel):
    photo_id: int
    views: int
    downloads: int


class LabelCount(BaseModel):
    label: str
    count: int


class EventStats(BaseModel):
    last_day: date  # the window ends here: the server's today, which need not be the browser's
    totals: Counts
    days: list[DayCounts]  # only days something happened, oldest first
    top_photos: list[TopPhoto]  # by views plus downloads
    countries: list[LabelCount]  # of visits: ISO country codes
    systems: list[LabelCount]  # of visits: iOS, Android, ...
    browsers: list[LabelCount]  # of visits: Safari, Instagram, ...


_FIELD = {"visit": "visits", "search": "searches", "view": "views", "download": "downloads"}


def _per_day(db: Session, event_id: int, since: date) -> list[DayCounts]:
    rows = db.execute(
        select(Stat.day, Stat.kind, func.sum(Stat.count))
        .where(Stat.event_id == event_id, Stat.day >= since, Stat.kind.in_(COUNTED))
        .group_by(Stat.day, Stat.kind)
        .order_by(Stat.day)
    )
    days: dict[date, DayCounts] = {}
    for day, kind, n in rows:
        setattr(days.setdefault(day, DayCounts(day=day, visits=0, searches=0, views=0, downloads=0)), _FIELD[kind], n)
    return list(days.values())


def _top_photos(db: Session, event_id: int, since: date) -> list[TopPhoto]:
    rows = db.execute(
        select(Stat.photo_id, Stat.kind, func.sum(Stat.count))
        .where(Stat.event_id == event_id, Stat.day >= since, Stat.photo_id != 0, Stat.kind.in_(("view", "download")))
        .group_by(Stat.photo_id, Stat.kind)
    )
    top: dict[int, TopPhoto] = {}
    for photo_id, kind, n in rows:
        setattr(top.setdefault(photo_id, TopPhoto(photo_id=photo_id, views=0, downloads=0)), _FIELD[kind], n)
    alive = set(db.scalars(select(Photo.id).where(Photo.event_id == event_id, Photo.id.in_(top))))
    ranked = sorted((t for t in top.values() if t.photo_id in alive), key=lambda t: -(t.views + t.downloads))
    return ranked[:TOP]


def _breakdown(db: Session, event_id: int, since: date, kind: str) -> list[LabelCount]:
    rows = db.execute(
        select(Stat.label, func.sum(Stat.count).label("n"))
        .where(Stat.event_id == event_id, Stat.day >= since, Stat.kind == kind)
        .group_by(Stat.label)
        .order_by(func.sum(Stat.count).desc())
        .limit(TOP)
    )
    return [LabelCount(label=label, count=n) for label, n in rows]


@router.get("")
def event_stats(
    days: int = Query(30, ge=1, le=730), event: Event = Depends(get_event), db: Session = Depends(get_db)
) -> EventStats:
    last_day = date.today()
    since = last_day - timedelta(days=days - 1)
    per_day = _per_day(db, event.id, since)
    totals = Counts(**{f: sum(getattr(d, f) for d in per_day) for f in Counts.model_fields})
    country, system, browser = (_breakdown(db, event.id, since, kind) for kind in BREAKDOWNS)
    return EventStats(
        last_day=last_day,
        totals=totals,
        days=per_day,
        top_photos=_top_photos(db, event.id, since),
        countries=country,
        systems=system,
        browsers=browser,
    )
