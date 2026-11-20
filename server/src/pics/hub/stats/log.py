"""Writing the counters. A counter must never fail or slow the request it counts: every write is
best-effort, on its own database session, and an error is logged and dropped."""

import logging
from collections.abc import Callable
from datetime import date, timedelta

from fastapi import Request
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from pics.hub.stats import visitor
from pics.hub.stats.models import Stat

log = logging.getLogger(__name__)
Row = tuple[int, int, str, str]  # event id, photo id (0: the whole event), kind, label
RETENTION_DAYS = 730

# What the Activity panel adds up per day, and what it breaks a visit down by.
COUNTED = ("visit", "search", "view", "download")
BREAKDOWNS = ("country", "os", "browser")


class Stats:
    def __init__(self, sessions: sessionmaker):
        self._sessions = sessions

    def record(self, event_id: int, kind: str, label: str = "", photo_id: int = 0) -> None:
        self._write(lambda: [(event_id, photo_id, kind, label)])

    def visit(self, request: Request, event_id: int) -> None:
        """One person opening the event: the visit itself, plus where from and on what."""
        self._write(
            lambda: [(event_id, 0, "visit", "")]
            + [(event_id, 0, kind, label) for kind, label in visitor.labels(request).items()]
        )

    def prune(self) -> None:
        with self._sessions() as db:
            db.execute(delete(Stat).where(Stat.day < date.today() - timedelta(days=RETENTION_DAYS)))
            db.commit()

    def _write(self, make_rows: Callable[[], list[Row]]) -> None:
        """`make_rows` runs inside the guard too: working out the labels can fail like the write can."""
        try:
            rows = make_rows()
            with self._sessions() as db:
                for event_id, photo_id, kind, label in rows:
                    _bump(db, event_id, photo_id, kind, label)
                db.commit()
        except Exception:
            log.exception("could not record stats")


def forget_photos(db: Session, photo_ids: list[int]) -> None:
    """Drop the per-photo counters of photos that are gone: SQLite reuses the highest id, and a new photo
    must not start with a dead one's counts. The caller commits."""
    db.execute(delete(Stat).where(Stat.photo_id.in_(photo_ids)))


def _bump(db: Session, event_id: int, photo_id: int, kind: str, label: str) -> None:
    """Add one to a counter, making it first if need be (SQLite upsert)."""
    stmt = insert(Stat).values(event_id=event_id, photo_id=photo_id, day=date.today(), kind=kind, label=label, count=1)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=["event_id", "photo_id", "day", "kind", "label"], set_={"count": Stat.count + 1}
        )
    )
