"""Delete trashed files for good: after the grace period, or all of them when the owner asks.

Also sweeps interrupted-upload junk out of `_incoming`: the photos volume can't be deleted, so the
junk moves to the trash volume, where the same loop deletes it. See docs/storage.md.
"""

import logging
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from pics.config import HubSettings
from pics.copyparty import Copyparty, CopypartyError, join
from pics.hub.deps import Previews
from pics.hub.events.models import Event
from pics.hub.events.routes import event_photos
from pics.hub.photos.models import FileState, Photo, PhotoFile
from pics.hub.settings_runtime import effective

log = logging.getLogger(__name__)
CHECK_EVERY_S = 3600
INCOMING = "_incoming"  # the folder the importer uploads through; a truncated upload is junk
JUNK_AFTER = timedelta(days=1)  # a completed upload never waits in `_incoming` this long


def trashed(db: Session, older_than: datetime | None = None) -> list[PhotoFile]:
    query = select(PhotoFile).where(PhotoFile.state == FileState.trashed)
    if older_than:
        query = query.where(PhotoFile.trashed_at < older_than)
    return list(db.scalars(query))


def purge(db: Session, copyparty: Copyparty, previews: Previews, files: list[PhotoFile]) -> tuple[int, list[str]]:
    deleted, errors = 0, []
    for f in files:
        try:
            copyparty.delete(f.trash_path)
        except CopypartyError as e:
            errors.append(f"{f.name}: {e}")
            continue
        f.state, f.trash_path, f.path = FileState.deleted, None, None
        deleted += 1
        db.commit()  # one at a time, so a crash mid-way leaves the DB truthful
    _drop_previews_of_gone_photos(db, previews, {f.photo_id for f in files})
    return deleted, errors


def _drop_previews_of_gone_photos(db: Session, previews: Previews, photo_ids: set[int]) -> None:
    photos = db.scalars(select(Photo).where(Photo.id.in_(photo_ids)).options(selectinload(Photo.files)))
    previews.delete([p.id for p in photos if all(f.state == FileState.deleted for f in p.files)])


def sweep_incoming(copyparty: Copyparty, now: datetime | None = None, older_than: timedelta = JUNK_AFTER) -> int:
    """Move `_incoming` files older than `older_than` to the trash volume's `_incoming`. The service
    account may not delete on the photos volume, so the move is the only way out; the files are junk
    (every finished upload is moved away within seconds), but moving is cheap and idempotent. A name
    collision on the destination (another sweep crashed mid-move) gets a numbered suffix."""
    cut = (now or datetime.now()).timestamp() - older_than.total_seconds()
    folder = join(copyparty.root, INCOMING)
    moved = 0
    for f in copyparty.list_files(folder):
        if f["ts"] >= cut:
            continue
        src = join(folder, f["name"])
        original = Path(f["name"])
        for attempt in range(20):
            name = original.name if not attempt else f"{original.stem}-{attempt}{original.suffix}"
            dest = join(copyparty.trash_root, INCOMING, name)
            try:
                copyparty.move(src, dest)
                moved += 1
                break
            except CopypartyError as e:
                if copyparty.exists(dest):
                    continue  # that destination name is taken; next suffix
                log.warning("sweep: could not move %s: %s; leaving it for the next sweep", src, e)
                break
        else:
            log.error("sweep: no free name for %s in the trash; leaving it for the next sweep", src)
    return moved


def purge_incoming_junk(copyparty: Copyparty, now: datetime | None = None, days: int = 0) -> tuple[int, list[str]]:
    """Delete junk the sweep moved into `<trash root>/_incoming`, after the trash's own grace period."""
    cut = (now or datetime.now()).timestamp() - days * 86400
    deleted, errors = 0, []
    folder = join(copyparty.trash_root, INCOMING)
    for f in copyparty.list_files(folder):
        if f["ts"] < cut:
            try:
                copyparty.delete(join(folder, f["name"]))
                deleted += 1
            except CopypartyError as e:
                errors.append(f"{f['name']}: {e}")
    return deleted, errors


def forget_finished_galleries(db: Session, previews: Previews) -> None:
    """Finish deleted galleries once the purge has taken every one of their files: the event's rows and
    previews go, and its share link dies with the row. A gallery restored by the owner is unflagged, so
    it's never seen here."""
    events = db.scalars(select(Event).where(Event.deleted.is_(True)))
    for event in events:
        photos = event_photos(db, event)
        if any(f.state != FileState.deleted for p in photos for f in p.files):
            continue  # present or trashed files are still restorable / still waiting (pending)
        previews.delete([p.id for p in photos])
        db.delete(event)  # photos, files, faces, numbers cascade
        db.commit()


def purge_cycle(sessions: sessionmaker, copyparty: Copyparty, previews: Previews, settings: HubSettings) -> None:
    """One hourly pass; files that couldn't be deleted are logged and retried on the next pass."""
    with sessions() as db:
        days = effective(db, settings).trash_days
        if days > 0:
            _, errors = purge(db, copyparty, previews, trashed(db, datetime.now() - timedelta(days=days)))
            _, junk_errors = purge_incoming_junk(copyparty, days=days)
            for error in errors + junk_errors:
                log.warning("purge: %s", error)
        # Runs even with the purge off: a hand-emptied trash still needs its deleted galleries finished.
        forget_finished_galleries(db, previews)
    sweep_incoming(copyparty)


def start_purger(sessions: sessionmaker, copyparty: Copyparty, previews: Previews, settings: HubSettings) -> None:
    """Hourly: purge files that have been in the trash longer than `trash_days` (the runtime override,
    else the config; 0 disables the purge), then sweep `_incoming` junk into the trash and delete what
    the earlier sweeps left there, then finish off deleted galleries that are fully purged."""

    def loop():
        while True:
            try:
                purge_cycle(sessions, copyparty, previews, settings)
            except Exception:  # the NAS being briefly down must not kill the purger for good
                log.exception("trash purge failed; retrying in an hour")
            time.sleep(CHECK_EVERY_S)

    threading.Thread(target=loop, daemon=True).start()