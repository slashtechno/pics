"""Writing the counters. A counter must never fail or slow the request it counts: every write is
best-effort, on its own database session, and an error is logged and dropped."""

import logging
from datetime import date, timedelta

from fastapi import Request
from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session, sessionmaker

from pics.hub.stats import visitor
from pics.hub.stats.models import Stat

log = logging.getLogger(__name__)
RETENTION_DAYS = 730

# What the Activity panel adds up per day, and what it breaks a visit down by.
COUNTED = ("visit", "search", "view", "download")
BREAKDOWNS = ("country", "os", "browser")


class Stats:
    def __init__(self, sessions: sessionmaker):
        self._sessions = sessions

    def record(self, event_id: int, kind: str, label: str = "", photo_id: int = 0) -> None:
        self._write([(event_id, photo_id, kind, label)])

    def visit(self, request: Request, event_id: int) -> None:
        """One person opening the event: the visit itself, plus where from and on what."""
        rows = [(event_id, 0, "visit", "")]
        rows += [(event_id, 0, kind, label) for kind, label in visitor.labels(request).items()]
        self._write(rows)

    def prune(self) -> None:
        with self._sessions() as db:
            db.execute(delete(Stat).where(Stat.day < date.today() - timedelta(days=RETENTION_DAYS)))
            db.commit()

    def _write(self, rows: list[tuple[int, int, str, str]]) -> None:
        try:
            with self._sessions() as db:
                for event_id, photo_id, kind, label in rows:
                    _bump(db, event_id, photo_id, kind, label)
                db.commit()
        except Exception:
            log.exception("could not record stats")


def _bump(db: Session, event_id: int, photo_id: int, kind: str, label: str) -> None:
    """Add one to a counter, making it first if need be (SQLite upsert)."""
    stmt = insert(Stat).values(event_id=event_id, photo_id=photo_id, day=date.today(), kind=kind, label=label, count=1)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=["event_id", "photo_id", "day", "kind", "label"], set_={"count": Stat.count + 1}
        )
    )
