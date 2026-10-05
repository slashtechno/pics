import re
from datetime import date
from pathlib import Path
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
    share_url: str  # the address to hand out: the link name once there is one, else the random token
    token_url: str  # always the random, unguessable link, with or without a link name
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
    token_url = f"{settings.public_url.rstrip('/')}/e/{event.share_token}"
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
        token_url=token_url,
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


class PendingForecast(BaseModel):
    """What Forget the unfinished uploads will do, asked before doing it. Lookup in the event's own
    folders first: a "pending" file whose bytes did arrive there is adopted as present, never
    forgotten. (A copy still sitting in `_incoming` is the importer's: mid-flight, or swept.)"""

    arrived: int  # uploads on the NAS (marked uploaded now, not forgotten)
    forgotten: int  # uploads not on the NAS: forgotten, and their pending rows dropped
    doomed: list[str]  # photos whose every file is forgotten: they go, entirely, with previews


class DroppedPending(BaseModel):
    adopted: int  # uploads that turned out to be on the NAS: marked present
    dropped_files: int  # uploads that never arrived and are now forgotten
    dropped_photos: int  # photos left with no file at all
    event_gone: bool  # nothing was left, so the event's row went too


def _pending_by_arrival(event: Event, db: Session, copyparty: Copyparty) -> tuple[list[PhotoFile], dict[str, str]]:
    """The event's pending files, split by whether their bytes are in the event's folders. "Pending"
    means only "not yet marked": a crash between an upload and its mark leaves a file both present
    and pending. Lookup by (name, size) anywhere in those folders — the importer's clash renames and
    sub-folders both make exact paths unreliable. A file still in `_incoming` is not counted: either
    the importer owns it (it will finish the move and the mark) or the sweep takes it as junk."""
    photos = list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
    pending = [f for p in photos for f in p.files if f.state == FileState.pending]
    on_nas = {}
    for path, size in copyparty.walk(event.folder):
        on_nas.setdefault((Path(path).name, size), path)
    arrived = {}
    for f in pending:
        path = on_nas.get((f.name, f.size))
        if path:
            arrived[f.id] = path
    return pending, arrived


@router.get("/{event_id}/pending")
def forecast_pending(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
) -> PendingForecast:
    """What Forget the unfinished uploads will do: `arrived` files are adopted, `forgotten` are
    dropped, and `doomed` lists the photos that would be left with no files at all (names, so the
    owner consents knowingly)."""
    photos = list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
    pending, arrived = _pending_by_arrival(event, db, copyparty)
    if not pending:
        raise HTTPException(404, "No unfinished uploads in this event")
    pending_ids = {f.id for f in pending}
    doomed = [p.stem for p in photos if not _left_with_files(p, pending_ids, arrived)]
    return PendingForecast(arrived=len(arrived), forgotten=len(pending_ids) - len(arrived), doomed=doomed)


def _left_with_files(p: Photo, pending_ids: set[int], arrived: dict[int, str]) -> bool:
    """Whether the forget leaves this photo with any file row at all: arrived pending files become
    present, everything present/trashed just stays, so only a photo whose every row is a forgotten
    pending file goes away."""
    rows = [f for f in p.files if f.state != FileState.deleted]
    return any(f.id in arrived or f.state in (FileState.present, FileState.trashed) for f in rows)


@router.delete("/{event_id}/pending")
def drop_pending_uploads(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    previews: Previews = Depends(get_previews),
    copyparty: Copyparty = Depends(get_copyparty),
) -> DroppedPending:
    """Forget an import that was stopped or crashed and won't be resumed. First, pending files whose
    bytes DID reach the NAS are adopted as present (a crash can land between an upload and its
    mark); then the genuinely-never-arrived rows are forgotten; a photo left with no files goes,
    with its previews, along with an event left empty. Safe to run while an import is still
    uploading: in-flight files are either already on the NAS (adopted) or genuinely absent (and if
    one lands later, the importer reports its mark landing in a gone row)."""
    photos = list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))
    pending, arrived = _pending_by_arrival(event, db, copyparty)
    if not pending:
        raise HTTPException(404, "No unfinished uploads in this event")
    out = DroppedPending(adopted=len(arrived), dropped_files=0, dropped_photos=0, event_gone=False)
    for f in pending:
        if f.id in arrived:
            f.path, f.state = arrived[f.id], FileState.present  # adopted: it was there all along
        else:
            db.delete(f)  # the hash dies with the row: that file would be re-imported like any new file
            out.dropped_files += 1
    db.commit()
    gone_previews = []
    for p in photos:
        db.refresh(p)
        if not [f for f in p.files if f.state != FileState.deleted]:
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
