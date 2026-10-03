"""Delete trashed files for good: after the grace period, or all of them when the owner asks."""

import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from proofs.copyparty import Copyparty, CopypartyError
from proofs.hub.deps import Previews
from proofs.hub.photos.models import FileState, Photo, PhotoFile

log = logging.getLogger(__name__)
CHECK_EVERY_S = 3600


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


def start_purger(sessions: sessionmaker, copyparty: Copyparty, previews: Previews, days: int) -> None:
    """Hourly: delete files that have been in the trash longer than `days`. 0 disables it."""
    if days <= 0:
        return

    def loop():
        while True:
            try:
                with sessions() as db:
                    purge(db, copyparty, previews, trashed(db, datetime.now() - timedelta(days=days)))
            except Exception:  # the NAS being briefly down must not kill the purger for good
                log.exception("trash purge failed; retrying in an hour")
            time.sleep(CHECK_EVERY_S)

    threading.Thread(target=loop, daemon=True).start()
