import re
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, selectinload

from pics.config import HubSettings
from pics.copyparty import Copyparty, join
from pics.hub.db import get_db
from pics.hub.deps import Previews, get_copyparty, get_previews, get_settings
from pics.hub.events.models import Event, new_share_token
from pics.hub.photos.models import Decision, FileState, Photo, PhotoFile
from pics.hub.share.access import visible
from pics.hub.trash.moves import execute_moves
from pics.hub.trash.plan import Move, make_plan, trash_path

router = APIRouter(prefix="/events", tags=["events"])


class EventIn(BaseModel):
    name: str
    date: date
    folder: str | None = Field(None, pattern=r"^[^/\\]+$")  # existing folder name in the photos volume (reindex)


SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


class EventPatch(BaseModel):
    name: str | None = None
    visibility: Literal["private", "link", "discoverable"] | None = None
    slug: str | None = None  # "" clears the address
    slug_aliases: str | None = None  # csv; "" clears
    gallery: bool | None = None
    watermark: bool | None = None
    watermark_website: bool | None = None
    watermark_instagram: bool | None = None
    hidden_mark: bool | None = None
    reduce_downloads: bool | None = None


def _slugs_of(db: Session) -> set[str]:
    """Every public name any event claims: slugs and aliases together, so nothing collides.
    Aliases are stored comma-wrapped (`",a,b,"`), so splitting is exact, never substrings."""
    names = set()
    for slug, aliases in db.execute(select(Event.slug, Event.slug_aliases)):
        if slug:
            names.add(slug)
        names.update(a for a in aliases.split(",") if a)
    return names


def _slugify(name: str) -> str:
    """A starting address from the event's name: "Championship / game" -> "championship-game"."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48].strip("-") or "event"


def _slugs(event: Event) -> set[str]:
    """Every name this event claims: its slug plus all aliases."""
    return ({event.slug} if event.slug else set()) | {a for a in event.slug_aliases.split(",") if a}


class EventOut(BaseModel):
    id: int
    name: str
    date: date
    folder: str
    visibility: str
    slug: str | None
    slug_aliases: str
    gallery: bool
    watermark: bool
    watermark_website: bool
    watermark_instagram: bool
    hidden_mark: bool
    reduce_downloads: bool
    share_url: str
    photo_count: int
    undecided_count: int
    shared_count: int
    deleted: bool


def get_event(event_id: int, db: Session = Depends(get_db)) -> Event:
    event = db.get(Event, event_id)
    if not event or event.is_canary or event.deleted:
        raise HTTPException(404, "No such event")
    return event


def _out(event: Event, db: Session, settings: HubSettings) -> EventOut:
    counts = dict(
        db.execute(
            select(Photo.decision, func.count()).where(Photo.event_id == event.id).group_by(Photo.decision)
        ).all()
    )
    shared = db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id, visible()))
    address = event.slug if event.slug and event.visibility != "private" else event.share_token
    return EventOut(
        id=event.id,
        name=event.name,
        date=event.date,
        folder=event.folder,
        visibility=event.visibility,
        slug=event.slug,
        slug_aliases=event.slug_aliases.strip(","),
        gallery=event.gallery,
        watermark=event.watermark,
        watermark_website=event.watermark_website,
        watermark_instagram=event.watermark_instagram,
        hidden_mark=event.hidden_mark,
        reduce_downloads=event.reduce_downloads,
        share_url=f"{settings.public_url.rstrip('/')}/e/{address}",
        photo_count=sum(counts.values()),
        undecided_count=counts.get(Decision.undecided, 0),
        shared_count=shared,
        deleted=event.deleted,
    )


@router.get("")
def list_events(
    include_deleted: bool = False,
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
) -> list[EventOut]:
    where = Event.is_canary.is_(False)
    if not include_deleted:
        where = and_(where, Event.deleted.is_(False))  # deleted galleries sit in the trash; see them via ?include_deleted=
    events = db.scalars(select(Event).where(where).order_by(Event.date.desc(), Event.id.desc()))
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
    patch = body.model_dump(exclude_none=True)
    if "slug" in patch or "slug_aliases" in patch:  # '' clears; public names, so validate before writing
        slug = (patch.get("slug") or "").strip().lower()
        aliases = {a.strip().lower() for a in (patch.get("slug_aliases") or "").split(",") if a.strip()}
        new_names = ({slug} if slug else set()) | aliases
        for name in new_names:
            if not SLUG.fullmatch(name):
                raise HTTPException(422, f"'{name}' isn't a valid slug: lowercase letters, digits, dashes")
        clash = new_names & (_slugs_of(db) - _slugs(event))
        if clash:
            raise HTTPException(409, f"'{clash.pop()}' is already in use by another event")
        event.slug = slug or None
        event.slug_aliases = f",{','.join(sorted(aliases))}," if aliases else ""
    for field, value in patch.items():
        if field not in ("slug", "slug_aliases"):
            setattr(event, field, value)
    if event.visibility == "discoverable" and not event.slug:
        # The home page links to the slug, so a listed event needs one: derive it, and let the owner
        # rename it (the old one goes to aliases) from the Share panel.
        taken = _slugs_of(db) - _slugs(event)
        base, slug, n = _slugify(event.name), _slugify(event.name), 2
        while slug in taken:
            slug, n = f"{base}-{n}", n + 1
        event.slug = slug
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
    moved: int  # files moved into the trash volume; restorable until the purge
    left: int  # files that couldn't be moved; if any, the gallery stays visible so you can retry
    errors: list[str]


@router.delete("/{event_id}")
def delete_event(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
    confirmed: str = "",
) -> DeletedEventOut:
    """Delete a whole event gallery: its files move to the trash volume now, restorably, and the
    hourly purge deletes them for good when their grace ends -- that purge also finishes the event
    (rows, previews, share link). The gallery is hidden from everyone starting at the delete.
    `confirmed` must spell the event's name. Safe to re-run after a crash at any step."""
    if confirmed != event.name:
        raise HTTPException(400, f'Type the event name (“{event.name}”) to confirm deleting it')
    photos = list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
    pending = sum(1 for p in photos for f in p.files if f.state == FileState.pending)
    if pending:
        raise HTTPException(409, f"{pending} files are still uploading; let the import finish, then try again")
    moves = [
        Move(f.id, f.name, f.size, f.path, trash_path(copyparty.root, copyparty.trash_root, f), True)
        for p in photos
        for f in p.files
        if f.state == FileState.present
    ]
    moved, _, errors = execute_moves(moves, db, copyparty)
    # Fresh counts, not the snapshot: a concurrent upload could have flipped a pending file to present
    # after the census above. Only when every file now rests in the trash is the gallery "deleted".
    counts = {
        state: n
        for state, n in db.execute(
            select(PhotoFile.state, func.count())
            .join(Photo, PhotoFile.photo_id == Photo.id)
            .where(Photo.event_id == event.id)
            .group_by(PhotoFile.state)
        ).all()
    }
    left = counts.get(FileState.present, 0)
    if not left and not counts.get(FileState.pending):
        event.deleted = True  # hidden from the owner's list and from every share link from here on
        db.commit()
    return DeletedEventOut(moved=moved, left=left, errors=errors)


class DroppedPending(BaseModel):
    dropped_files: int  # uploads that never finished and are now forgotten
    dropped_photos: int  # photos left with no file at all
    event_gone: bool  # nothing was left, so the event's row went too


@router.delete("/{event_id}/pending")
def drop_pending_uploads(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
) -> DroppedPending:
    """Forget an import that was stopped or crashed and won't be resumed: the files that never arrived
    are deleted from the event. Photos left file-less go (with their previews), and an event left with
    no photos at all goes with them. Only sensible while no import is running: a running one holds
    these files' ids and will mark them uploaded into the void."""
    photos = list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
    pending = [f for p in photos for f in p.files if f.state == FileState.pending]
    if not pending:
        raise HTTPException(404, "No unfinished uploads in this event")
    out = DroppedPending(dropped_files=len(pending), dropped_photos=0, event_gone=False)
    gone_previews = []
    for f in pending:
        db.delete(f)  # the hash dies with the row: that file would be re-imported like any new file
    db.commit()
    for p in photos:
        db.refresh(p)
        if not p.files:  # a file-less photo has nothing left to show or decide on
            gone_previews.append(p.id)
            db.delete(p)
            out.dropped_photos += 1
    db.commit()
    previews.delete(gone_previews)
    if not db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id)):
        db.delete(event)
        db.commit()
        out.event_gone = True
    return out


@router.post("/{event_id}/restore")
def restore_event(
    event_id: int,
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
    settings: HubSettings = Depends(get_settings),
) -> EventOut:
    """Undelete a gallery while its files still wait in the trash: the files its decisions say to
    keep come back out; rejected photos stay trashed on their own schedule."""
    event = db.get(Event, event_id)
    if not event or event.is_canary or not event.deleted:
        raise HTTPException(404, "No such deleted event")
    photos = list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
    plan = make_plan(photos, copyparty.root, copyparty.trash_root)
    _, restored, _ = execute_moves([m for m in plan.moves if not m.to_trash], db, copyparty)
    event.deleted = False
    db.commit()
    return _out(event, db, settings)
