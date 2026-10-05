"""A daily copy of the database, so decisions and sharing survive losing pics.db. See docs/deploy.md."""

import logging
import sqlite3
import threading
import time
from contextlib import closing
from datetime import date
from pathlib import Path

from sqlalchemy.orm import sessionmaker

from pics.config import HubSettings
from pics.hub.db import db_path
from pics.hub.settings.effective import effective

log = logging.getLogger(__name__)
CHECK_EVERY_S = 3600


def snapshot(data_dir: Path, dest: Path) -> None:
    """A consistent copy even while the hub writes (sqlite's backup API). Appears under `dest` only once complete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".partial")
    partial.unlink(missing_ok=True)
    with closing(sqlite3.connect(db_path(data_dir))) as src, closing(sqlite3.connect(partial)) as out:
        src.backup(out)
    partial.rename(dest)


def daily_backup(data_dir: Path, keep: int, today: date | None = None) -> bool:
    """Write today's snapshot unless it exists, then drop all but the newest `keep`. True if one was written."""
    folder = data_dir / "backups"
    dest = folder / f"pics-{today or date.today()}.db"
    written = not dest.exists()
    if written:
        snapshot(data_dir, dest)
    for old in sorted(folder.glob("pics-*.db"))[:-keep]:
        old.unlink()
    return written


def start_backups(sessions: sessionmaker, data_dir: Path, settings: HubSettings) -> None:
    """Hourly check that today's snapshot exists, and keep `backups_keep` (the runtime override, else the
    config). 0 disables it."""

    def loop():
        while True:
            try:
                with sessions() as db:
                    keep = effective(db, settings).backups_keep
                if keep > 0:
                    daily_backup(data_dir, keep)
            except Exception:
                log.exception("database backup failed; retrying in an hour")
            time.sleep(CHECK_EVERY_S)

    threading.Thread(target=loop, daemon=True).start()
