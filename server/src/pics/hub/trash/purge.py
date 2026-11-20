"""Delete trashed files for good: after the grace period, or all of them when the owner asks.

Also sweeps interrupted-upload junk out of `_incoming`: the photos volume can't be deleted, so the
junk moves to the trash volume, where the same loop deletes it. See docs/storage.md.
"""

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from pics.config import HubSettings
from pics.hub.events.deps import event_photos
from pics.hub.events.models import Event
from pics.hub.photos.covers import clear_pick_of
from pics.hub.photos.models import FileState, Photo, PhotoFile, PurgedFile
from pics.hub.previews import Previews
from pics.hub.settings.effective import effective
from pics.hub.stats.log import forget_photos
from pics.hub.trash.ops import FileOps
from pics.storage import Storage, StorageError, join

log = logging.getLogger(__name__)
CHECK_EVERY_S = 3600
INCOMING = "_incoming"  # the folder the importer uploads through; a truncated upload is junk
JUNK_AFTER = timedelta(days=1)  # a completed upload never waits in `_incoming` this long


def trashed(db: Session, older_than: datetime | None = None) -> list[PhotoFile]:
    query = select(PhotoFile).where(PhotoFile.state == FileState.trashed)
    if older_than:
        query = query.where(PhotoFile.trashed_at < older_than)
    return list(db.scalars(query))


def purge(
    db: Session,
    storage: Storage,
    previews: Previews,
    files: list[PhotoFile],
    on_each: Callable[[], None] = lambda: None,
) -> tuple[int, list[str]]:
    """Delete these trashed files. `on_each` is called once per file, deleted or failed."""
    deleted, errors = 0, []
    for f in files:
        try:
            storage.delete(storage.at_trash(f.trash_path))
        except StorageError as e:
            errors.append(f"{f.name}: {e}")
        else:
            f.state, f.trash_path, f.path = FileState.deleted, None, None
            deleted += 1
            db.commit()  # one at a time, so a crash mid-way leaves the DB truthful
        on_each()
    retire_purged_photos(db, previews)
    return deleted, errors


def retire_purged_photos(db: Session, previews: Previews) -> int:
    """A photo with no file left (every one purged, or the rows gone after an interrupted forget or a re-import) keeps nothing but its files' hashes (`PurgedFile`, so importing the same
    files again still skips them): the photo, its faces, numbers, previews, counters and any cover pick go. It looks at
    every photo, not just the ones this purge touched, so a crash between the per-file commits and here is finished
    by the next purge. Returns how many photos went."""
    fully_purged = select(Photo.id).where(~exists().where(PhotoFile.photo_id == Photo.id, PhotoFile.state != FileState.deleted))
    # The hashes go in first, in one statement: it is a write, so SQLite takes the write lock here and holds it until the
    # commit. An import that brings a file back can't slip in between choosing the photos and deleting them.
    db.execute(
        insert(PurgedFile)
        .from_select(["sha256"], select(PhotoFile.sha256).where(PhotoFile.photo_id.in_(fully_purged)))
        .on_conflict_do_nothing()
    )
    photos = db.scalars(select(Photo).where(Photo.id.in_(fully_purged))).all()
    ids = [p.id for p in photos]
    clear_pick_of(db, ids)
    forget_photos(db, ids)
    for p in photos:
        db.delete(p)
    previews.delete(ids)  # before the commit frees the ids: the highest one is handed to the next photo
    db.commit()
    return len(ids)


def sweep_incoming(storage: Storage, now: datetime | None = None, older_than: timedelta = JUNK_AFTER) -> int:
    """Move `_incoming` files older than `older_than` to the trash volume's `_incoming`. The service
    account may not delete on the photos volume, so the move is the only way out; the files are junk
    (every finished upload is moved away within seconds), but moving is cheap and idempotent. A name
    collision on the destination (another sweep crashed mid-move) gets a numbered suffix."""
    cut = (now or datetime.now()).timestamp() - older_than.total_seconds()
    folder = join(storage.root, INCOMING)
    moved = 0
    for f in storage.list_files(folder):
        if f.mtime >= cut:
            continue
        src = join(folder, f.name)
        original = Path(f.name)
        for attempt in range(20):
            name = original.name if not attempt else f"{original.stem}-{attempt}{original.suffix}"
            dest = join(storage.trash_root, INCOMING, name)
            try:
                storage.move(src, dest)
                moved += 1
                break
            except StorageError as e:
                if storage.exists(dest):
                    continue  # that destination name is taken; next suffix
                log.warning("sweep: could not move %s: %s; leaving it for the next sweep", src, e)
                break
        else:
            log.error("sweep: no free name for %s in the trash; leaving it for the next sweep", src)
    return moved


def purge_incoming_junk(storage: Storage, now: datetime | None = None, days: int = 0) -> tuple[int, list[str]]:
    """Delete junk the sweep moved into `<trash root>/_incoming`, after the trash's own grace period."""
    cut = (now or datetime.now()).timestamp() - days * 86400
    deleted, errors = 0, []
    folder = join(storage.trash_root, INCOMING)
    for f in storage.list_files(folder):
        if f.mtime < cut:
            try:
                storage.delete(join(folder, f.name))
                deleted += 1
            except StorageError as e:
                errors.append(f"{f.name}: {e}")
    return deleted, errors


def forget_finished_galleries(db: Session, previews: Previews) -> None:
    """Finish deleted galleries once the purge has taken every one of their files: the event's rows and
    previews go, and its share link dies with the row. A gallery restored by the owner is unflagged, so
    it's never seen here."""
    retire_purged_photos(db, previews)  # first: deleting the event below would drop its photos without keeping their hashes
    events = db.scalars(select(Event).where(Event.deleted.is_(True)))
    for event in events:
        photos = event_photos(db, event)
        if any(f.state != FileState.deleted for p in photos for f in p.files):
            continue  # present or trashed files are still restorable / still waiting (pending)
        previews.delete([p.id for p in photos])
        db.delete(event)  # photos, files, faces, numbers cascade
        db.commit()


def purge_cycle(
    sessions: sessionmaker, storage: Storage, previews: Previews, settings: HubSettings, ops: FileOps
) -> None:
    """One hourly pass; files that couldn't be deleted are logged and retried on the next pass. It skips the
    pass while the owner's own file operation runs: a restore must not have its files deleted from under it."""
    with ops.claim("The hourly trash cleanup") as free:
        if free:
            _purge_pass(sessions, storage, previews, settings)


def _purge_pass(sessions: sessionmaker, storage: Storage, previews: Previews, settings: HubSettings) -> None:
    with sessions() as db:
        days = effective(db, settings).trash_days
        if days > 0:
            _, errors = purge(db, storage, previews, trashed(db, datetime.now() - timedelta(days=days)))
            _, junk_errors = purge_incoming_junk(storage, days=days)
            for error in errors + junk_errors:
                log.warning("purge: %s", error)
            sweep_incoming(storage)  # only with the purge on: junk moved to the trash volume needs the purge to ever leave it
        # Runs even with the purge off: a hand-emptied trash still needs its deleted galleries finished.
        forget_finished_galleries(db, previews)
        previews.sweep_orphans(set(db.scalars(select(Photo.id))))


def start_purger(
    sessions: sessionmaker,
    storage: Storage,
    previews: Previews,
    settings: HubSettings,
    ops: FileOps,
    housekeeping: Callable[[], None] = lambda: None,
) -> None:
    """Hourly: purge files that have been in the trash longer than `trash_days` (the runtime override,
    else the config; 0 disables the purge), then sweep `_incoming` junk into the trash and delete what
    the earlier sweeps left there, then finish off deleted galleries that are fully purged and remove preview folders of photos that are gone."""

    def loop():
        while True:
            try:
                purge_cycle(sessions, storage, previews, settings, ops)
            except Exception:  # the NAS being briefly down must not kill the purger for good
                log.exception("trash purge failed; retrying in an hour")
            try:
                housekeeping()  # e.g. dropping old log rows, so the retention is kept without a restart
            except Exception:
                log.exception("housekeeping failed; retrying in an hour")
            time.sleep(CHECK_EVERY_S)

    threading.Thread(target=loop, daemon=True).start()
