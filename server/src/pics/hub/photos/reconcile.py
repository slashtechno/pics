"""Keep each photo's stored previews made from the file it is seen through now.

The importer cuts a photo's previews from its camera JPEG, else the RAW's embedded JPEG, and the hub stamps them
with which (`Previews`). That choice can change later: `keep_raw` trashes the JPEG, a restore brings it back,
or a JPEG joins a photo that was only a RAW. This sweep finds photos whose stamp no longer matches
`best_source` and cuts the previews again, so what the loupe shows, what zoom opens and what export hands out
agree. It is its own recovery: after a crash between a file move and the rebuild, the next sweep finds the
mismatch again. A photo with a file still uploading is left alone until the upload finishes."""

import logging
import threading
import time

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from pics.analysis.preview import LARGE_EDGE, encode_previews
from pics.hub.events.models import Event
from pics.hub.photos.models import FileState, Photo
from pics.hub.photos.source import best_source, open_best
from pics.hub.previews import Previews
from pics.storage import Storage

log = logging.getLogger(__name__)

PAUSE_BETWEEN_REBUILDS_S = 0.5  # every photo's original is read from the NAS; don't saturate it after an upgrade


def reconcile_photo(photo: Photo, storage: Storage, previews: Previews) -> bool:
    """Cut the photo's previews again if they were made from a different file than it is seen through now."""
    if any(f.state == FileState.pending for f in photo.files):
        return False
    want = best_source(photo)
    if want is None or previews.source(photo.id) == want:
        return False  # nothing to cut from keeps the old previews; their stamp still says what they show
    img, source = open_best(photo, storage, LARGE_EDGE)
    previews.save(photo.id, *encode_previews(img), source)
    return True


def reconcile(
    db: Session, storage: Storage, previews: Previews, photo_ids: set[int] | None = None, pause: float = 0
) -> int:
    """The number of photos whose previews were cut again. `photo_ids` limits the check; None checks every photo."""
    query = select(Photo).join(Event).where(Event.deleted.is_(False), Event.is_canary.is_(False))
    if photo_ids is not None:
        query = query.where(Photo.id.in_(photo_ids))
    rebuilt = 0
    for photo in db.scalars(query.options(selectinload(Photo.files))):
        try:
            if reconcile_photo(photo, storage, previews):
                rebuilt += 1
                time.sleep(pause)
        except Exception:  # one unreadable file must not stop the rest; the next sweep tries it again
            log.exception("previews of photo %s could not be made again", photo.id)
    return rebuilt


class PreviewSweeper:
    """Runs `reconcile` off the request that asked for it. Asks that arrive while it runs are folded into one more pass."""

    def __init__(self, sessions: sessionmaker, storage: Storage, previews: Previews, background: bool = True):
        self._sessions, self._storage, self._previews, self._background = sessions, storage, previews, background
        self._lock = threading.Lock()
        self._wanted: set[int] | None = set()  # None: everything
        self._running = False

    def sweep(self, photo_ids: set[int] | None = None) -> None:
        """Check these photos (None: all). Without a background thread, as in tests, it runs right here."""
        with self._lock:
            self._wanted = None if photo_ids is None or self._wanted is None else self._wanted | photo_ids
            if self._running:
                return
            self._running = True
        if self._background:
            threading.Thread(target=self._drain, daemon=True).start()
        else:
            self._drain()

    def _drain(self) -> None:
        pause = PAUSE_BETWEEN_REBUILDS_S if self._background else 0
        while True:
            with self._lock:
                wanted, self._wanted = self._wanted, set()
                if wanted is not None and not wanted:
                    self._running = False
                    return
            try:
                with self._sessions() as db:
                    reconcile(db, self._storage, self._previews, wanted, pause)
            except Exception:  # the NAS being briefly down must not wedge the sweeper
                log.exception("preview sweep failed; the next one tries again")
