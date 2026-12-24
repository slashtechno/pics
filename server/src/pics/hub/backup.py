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
        out.execute("PRAGMA journal_mode = DELETE")  # in WAL mode, every later look leaves -wal and -shm files beside it
    if not is_sound(partial):
        partial.unlink(missing_ok=True)
        raise RuntimeError("the snapshot failed its integrity check, so it was not kept")
    partial.rename(dest)


def is_sound(path: Path) -> bool:
    """Whether sqlite can open the file, finds nothing wrong with it, and it holds tables: a zero-byte file is a
    valid, empty database to sqlite, and no use as a backup."""
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as db:
            has_tables = db.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0] > 0
            return has_tables and db.execute("PRAGMA quick_check").fetchone() == ("ok",)
    except sqlite3.DatabaseError:
        return False


def daily_backup(data_dir: Path, keep: int, today: date | None = None) -> bool:
    """Write today's snapshot unless a sound one exists (an empty or damaged file is written again), then drop
    all but the newest `keep`. True if one was written."""
    folder = data_dir / "backups"
    dest = folder / f"pics-{today or date.today()}.db"
    written = not (dest.exists() and is_sound(dest))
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
