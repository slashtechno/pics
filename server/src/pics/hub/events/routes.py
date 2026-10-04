import re
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from pics.config import HubSettings
from pics.copyparty import Copyparty, CopypartyError, join
from pics.hub.db import get_db
from pics.hub.deps import Previews, get_copyparty, get_previews, get_settings
from pics.hub.events.models import Event, new_share_token
from pics.hub.photos.models import Decision, FileState, Photo
from pics.hub.share.access import visible
from pics.hub.trash.plan import trash_path

router = APIRouter(prefix="/events", tags=["events"])


class EventIn(BaseModel):
    name: str
    date: date
    folder: str | None = Field(None, pattern=r"^[^/\\]+$")  # existing folder name in the photos volume (reindex)


class EventPatch(BaseModel):
    name: str | None = None
    link_active: bool | None = None
    gallery: bool | None = None
    watermark: bool | None = None
    reduce_downloads: bool | None = None


class EventOut(BaseModel):
    id: int
    name: str
    date: date
    folder: str
    link_active: bool
    gallery: bool
    watermark: bool
    reduce_downloads: bool
    share_url: str
    photo_count: int
    undecided_count: int
    shared_count: int


def get_event(event_id: int, db: Session = Depends(get_db)) -> Event:
    event = db.get(Event, event_id)
    if not event or event.is_canary:
        raise HTTPException(404, "No such event")
    return event


def _out(event: Event, db: Session, settings: HubSettings) -> EventOut:
    counts = dict(
        db.execute(
            select(Photo.decision, func.count()).where(Photo.event_id == event.id).group_by(Photo.decision)
        ).all()
    )
    shared = db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id, visible()))
    return EventOut(
        id=event.id,
        name=event.name,
        date=event.date,
        folder=event.folder,
        link_active=event.link_active,
        gallery=event.gallery,
        watermark=event.watermark,
        reduce_downloads=event.reduce_downloads,
        share_url=f"{settings.public_url.rstrip('/')}/e/{event.share_token}",
        photo_count=sum(counts.values()),
        undecided_count=counts.get(Decision.undecided, 0),
        shared_count=shared,
    )


@router.get("")
def list_events(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> list[EventOut]:
    events = db.scalars(select(Event).where(Event.is_canary.is_(False)).order_by(Event.date.desc(), Event.id.desc()))
    return [_out(e, db, settings) for e in events]


@router.post("")
def create_event(
    body: EventIn,
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
    copyparty=Depends(get_copyparty),
) -> EventOut:
    if body.folder:
        folder = join(copyparty.root, body.folder)
        if db.scalar(select(Event).where(Event.folder == folder)):
            raise HTTPException(409, "An event already uses that folder")
    else:
        # Folder names stay readable in copyparty: "2026-10-03 Championship game"
        base = f"{body.date.isoformat()} {re.sub(r'[^\w\- ]+', '', body.name).strip() or 'event'}"
        folder, n = join(copyparty.root, base), 2
        while db.scalar(select(Event).where(Event.folder == folder)):
            folder, n = join(copyparty.root, f"{base} {n}"), n + 1
    event = Event(name=body.name.strip(), date=body.date, folder=folder)
    db.add(event)
    db.commit()
    return _out(event, db, settings)


@router.get("/{event_id}")
def read_event(
    event: Event = Depends(get_event), db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> EventOut:
    return _out(event, db, settings)


@router.patch("/{event_id}")
def update_event(
    body: EventPatch,
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
) -> EventOut:
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(event, field, value)
    db.commit()
    return _out(event, db, settings)


@router.post("/{event_id}/rotate-link")
def rotate_share_link(
    event: Event = Depends(get_event), db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> EventOut:
    """New share URL; the old one stops working."""
    event.share_token = new_share_token()
    db.commit()
    return _out(event, db, settings)


class DeletedEventOut(BaseModel):
    moved: int  # files moved into the trash volume
    deleted: int  # purged for good, right away
    left: int  # files the NAS still holds; if any, the gallery stays so you can try again
    errors: list[str]


@router.delete("/{event_id}")
def delete_event(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
    previews: Previews = Depends(get_previews),
    confirmed: str = "",
) -> DeletedEventOut:
    """Delete a whole event gallery: its photos are moved to the trash volume and deleted for good right
    away, then the rows and previews go and the share link dies with the row. `confirmed` must spell the
    event's name. Safe to re-run after a crash at any step: moves are adopted when the file is found at
    its destination already, and a purge that already happened counts as done."""
    if confirmed != event.name:
        raise HTTPException(400, f'Type the event name (“{event.name}”) to confirm deleting it')
    photos = list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
    pending = sum(1 for p in photos for f in p.files if f.state == FileState.pending)
    if pending:
        raise HTTPException(409, f"{pending} files are still uploading; let the import finish, then try again")
    out = DeletedEventOut(moved=0, deleted=0, left=0, errors=[])
    for p in photos:
        for f in p.files:
            if f.state == FileState.present:
                dest = trash_path(copyparty.root, copyparty.trash_root, f)
                try:
                    copyparty.move(f.path, dest)
                    out.moved += 1
                except CopypartyError as e:
                    # A crash after the move but before the commit leaves the file at its destination;
                    # adopting it there keeps a re-run going instead of piling up errors.
                    if not (copyparty.exists(dest) and not copyparty.exists(f.path)):
                        out.errors.append(f"{f.name}: {e}")
                        continue
                f.state, f.trash_path, f.trashed_at = FileState.trashed, dest, datetime.now()
                db.commit()  # each move recorded as it happens: any crash point re-runs
            if f.state == FileState.trashed:
                try:
                    copyparty.delete(f.trash_path)  # deleting the gallery is the point: no grace period
                    f.state, f.path, f.trash_path, f.trashed_at = FileState.deleted, None, None, None
                    out.deleted += 1
                    db.commit()
                except CopypartyError as e:
                    out.errors.append(f"{f.name}: {e}")
    out.left = sum(1 for p in photos for f in p.files if f.state in (FileState.present, FileState.trashed))
    if out.left:
        return out
    previews.delete([p.id for p in photos])
    db.delete(event)
    db.commit()
    return out
