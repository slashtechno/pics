import re
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, selectinload

from pics.config import HubSettings
from pics.copyparty import Copyparty, join
from pics.hub.db import get_db
from pics.hub.deps import Previews, get_copyparty, get_previews, get_settings
from pics.hub.events.models import Event, new_address
from pics.hub.photos.covers import cover_photo
from pics.hub.photos.models import Decision, FileState, Photo, PhotoFile
from pics.hub.photos.order import Sort
from pics.hub.share.access import visible
from pics.hub.share.notice import MAX_NOTICE
from pics.hub.trash.moves import execute_moves
from pics.hub.trash.plan import Move, make_plan, trash_path

router = APIRouter(prefix="/events", tags=["events"])


EventName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]  # delete asks you to retype it


class EventIn(BaseModel):
    name: EventName
    date: date
    folder: str | None = Field(None, pattern=r"^[^/\\]+$")  # existing folder name in the photos volume (reindex)


SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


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


def _names_taken(db: Session, exclude: Event | None = None) -> set[str]:
    """Every address and alias every *other* event claims. One namespace, so a name can only belong to
    one event: a rename can't quietly steal another event's link, and an alias can't shadow one."""
    names = set()
    for other in db.scalars(select(Event)):
        names |= {other.address} | other.alias_set()
    return names - ({exclude.address} | exclude.alias_set() if exclude else set())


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


def get_event(event_id: int, db: Session = Depends(get_db)) -> Event:
    event = db.get(Event, event_id)
    if not event or event.is_canary or event.deleted:
        raise HTTPException(404, "No such event")
    return event


def event_photos(db: Session, event: Event) -> list[Photo]:
    return list(db.scalars(select(Photo).where(Photo.event_id == event.id).options(selectinload(Photo.files))))


def _out(event: Event, db: Session, settings: HubSettings) -> EventOut:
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


def _set_links(event: Event, db: Session, links: dict[str, str]) -> None:
    """Apply a typed `address` and/or `aliases`. One namespace: names the owner types must be
    link-shaped and free; every value the event answered to before keeps working, as an alias the owner
    can delete to revoke a link."""
    typed_address = (links.get("address") or "").strip().lower()
    typed_aliases = {a.strip().lower() for a in (links.get("aliases") or "").split(",") if a.strip()}
    for name in ({typed_address} if typed_address else set()) | typed_aliases:
        if not SLUG.fullmatch(name):
            raise HTTPException(422, f"'{name}' isn't a valid link: lowercase letters, digits, dashes")
    address = typed_address or (new_address() if "address" in links else event.address)
    aliases = typed_aliases if "aliases" in links else event.alias_set()
    clash = ({address} | aliases) & _names_taken(db, exclude=event)
    if clash:
        raise HTTPException(409, f"'{clash.pop()}' is already in use by another event")
    aliases -= {address}  # an alias promoted back to being the address is no longer an alias
    if event.address and address != event.address:
        aliases.add(event.address)  # not validated: whatever the address already was, random string included
    event.address, event.aliases = address, ",".join(sorted(aliases))


def _set_cover(event: Event, db: Session, photo_id: int) -> None:
    """0 is the sentinel for automatic: exclude_none means a PATCH body can never carry a null."""
    picked = photo_id or None
    mine = select(Photo.id).where(Photo.id == picked, Photo.event_id == event.id)
    if picked and not db.scalar(mine):
        raise HTTPException(422, "That photo isn't in this event")
    if picked and not db.scalar(mine.where(visible())):
        raise HTTPException(422, "A cover has to be a photo guests can see — share it first")
    event.cover_photo_id = picked


@router.patch("/{event_id}")
def update_event(
    body: EventPatch,
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
) -> EventOut:
    patch = body.model_dump(exclude_none=True)
    links = {k: patch.pop(k) for k in ("address", "aliases") if k in patch}
    if links:
        _set_links(event, db, links)
    if "cover_photo_id" in patch:
        _set_cover(event, db, patch.pop("cover_photo_id"))
    for field, value in patch.items():  # what is left is plain columns
        setattr(event, field, value)
    db.commit()
    return _out(event, db, settings)


@router.post("/{event_id}/new-address")
def new_random_address(
    event: Event = Depends(get_event), db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> EventOut:
    """Hand the event a fresh random address. The old one keeps working as an alias: delete that alias
    (a PATCH) to lock it out. Nothing is lost by pressing this, which is the point."""
    event.aliases = ",".join(sorted(event.alias_set() | {event.address}))
    event.address = new_address()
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
    if not confirmed or confirmed != event.name:
        raise HTTPException(400, f'Type the event name (“{event.name}”) to confirm deleting it')
    photos = event_photos(db, event)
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


def _pending_by_arrival(
    event: Event, photos: list[Photo], copyparty: Copyparty
) -> tuple[list[PhotoFile], dict[int, str]]:
    """The event's pending files, split by whether their bytes are in the event's folders. "Pending"
    means only "not yet marked": a crash between an upload and its mark leaves a file both present
    and pending. Lookup by (name, size) anywhere in those folders — the importer's clash renames and
    sub-folders both make exact paths unreliable. A file still in `_incoming` is not counted: either
    the importer owns it (it will finish the move and the mark) or the sweep takes it as junk."""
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


def _left_with_files(p: Photo, arrived: dict[int, str]) -> bool:
    """Whether the forget leaves this photo with any file row at all: arrived pending files become
    present, everything present/trashed just stays, so only a photo whose every row is a forgotten
    pending file goes away."""
    rows = [f for f in p.files if f.state != FileState.deleted]
    return any(f.id in arrived or f.state in (FileState.present, FileState.trashed) for f in rows)


@router.get("/{event_id}/pending")
def forecast_pending(
    event: Event = Depends(get_event),
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
) -> PendingForecast:
    """What Forget the unfinished uploads will do: `arrived` files are adopted, `forgotten` are
    dropped, and `doomed` lists the photos that would be left with no files at all (names, so the
    owner consents knowingly)."""
    photos = event_photos(db, event)
    pending, arrived = _pending_by_arrival(event, photos, copyparty)
    if not pending:
        raise HTTPException(404, "No unfinished uploads in this event")
    doomed = [p.stem for p in photos if not _left_with_files(p, arrived)]
    return PendingForecast(arrived=len(arrived), forgotten=len(pending) - len(arrived), doomed=doomed)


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
    photos = event_photos(db, event)
    pending, arrived = _pending_by_arrival(event, photos, copyparty)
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


class RestoredEventOut(EventOut):
    errors: list[str]  # files that couldn't come back; if any, the gallery stays deleted so you can retry


@router.post("/{event_id}/restore")
def restore_event(
    event_id: int,
    db: Session = Depends(get_db),
    copyparty: Copyparty = Depends(get_copyparty),
    settings: HubSettings = Depends(get_settings),
) -> RestoredEventOut:
    """Undelete a gallery while its files still wait in the trash: the files its decisions say to
    keep come back out; rejected photos stay trashed on their own schedule. The gallery stays deleted
    until every kept file is back."""
    event = db.get(Event, event_id)
    if not event or event.is_canary or not event.deleted:
        raise HTTPException(404, "No such deleted event")
    photos = event_photos(db, event)

    def to_restore():
        return [m for m in make_plan(photos, copyparty.root, copyparty.trash_root).moves if not m.to_trash]

    _, _, errors = execute_moves(to_restore(), db, copyparty)
    if not to_restore():
        event.deleted = False
        db.commit()
    return RestoredEventOut(**_out(event, db, settings).model_dump(), errors=errors)
