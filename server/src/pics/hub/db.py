"""SQLite via SQLAlchemy. The schema comes from plain-SQL dbmate migrations in server/db/migrations/.

The database holds caches (analysis, previews, hashes) and access state (decisions, sharing, links).
The NAS folders are the truth for what exists; `pics reindex` rebuilds from them. See docs/architecture.md.
"""

import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

from fastapi import Request
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "db" / "migrations"

# Anyio's default ceiling for its worker threadpool — what Starlette's run_in_threadpool (and so every
# sync endpoint here) competes for. Kept as a plain number because anyio won't hand it out without a
# running event loop; test_repo compares it against anyio's real default, so a change there is caught.
THREADPOOL_CONCURRENCY = 40


class Base(DeclarativeBase):
    pass


def db_path(data_dir: Path) -> Path:
    return data_dir / "pics.db"


def make_engine(data_dir: Path) -> Engine:
    data_dir.mkdir(parents=True, exist_ok=True)
    # Anyio's threadpool is what actually runs every sync endpoint here (Starlette's
    # run_in_threadpool), and its default ceiling is 40. A pool smaller than that makes the *database*
    # the choke point: a guest gallery asking for its thumbnails left 15 connections checked out and
    # every other request — including the guest's own next thumb — waited on the pool for the whole
    # 30s timeout before dying with a 500. Sized to the threadpool, the pool can never be the thing
    # that blocks a request; the threads are, and they queue instead of failing. SQLite connections
    # are a file handle each, so the ceiling costs nothing.
    engine = create_engine(
        f"sqlite:///{db_path(data_dir)}", pool_size=THREADPOOL_CONCURRENCY, max_overflow=THREADPOOL_CONCURRENCY
    )

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        # SQLite ignores ON DELETE CASCADE unless foreign_keys is on, per connection
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")

    return engine


def dbmate(data_dir: Path, *args: str) -> str:
    """Run dbmate (installed with the dbmate-bin package) against this hub's database."""
    binary = shutil.which("dbmate") or str(Path(sys.executable).parent / "dbmate")
    cmd = [
        binary,
        "--url",
        f"sqlite:{db_path(data_dir)}",
        "--migrations-dir",
        str(MIGRATIONS_DIR),
        "--no-dump-schema",
        *args,
    ]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def migrate(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    dbmate(data_dir, "up")


def get_db(request: Request) -> Iterator[Session]:
    factory: sessionmaker = request.app.state.sessions
    with factory() as session:
        yield session
