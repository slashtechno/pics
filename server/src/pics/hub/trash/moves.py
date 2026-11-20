"""Execute a plan's moves on the NAS, recording each one as it happens.

Shared by apply (decisions), deleting a gallery, and restoring a deleted one: all three move files
between the photos volume and the trash volume on the owner's behalf. Safe to re-run after a crash at
any point: every move is committed as soon as it is recorded, and a move that happened before the
crash (file found at its destination, source gone) is adopted instead of retried.
"""

from collections.abc import Callable
from datetime import datetime

from sqlalchemy.orm import Session

from pics.hub.photos.models import FileState, PhotoFile
from pics.hub.trash.plan import Move
from pics.storage import Storage, StorageError


def execute_moves(
    moves: list[Move], db: Session, storage: Storage, on_each: Callable[[], None] = lambda: None
) -> tuple[int, int, list[str]]:
    """Run the moves for real. Returns (trashed, restored, errors); each file's new state is committed
    as soon as its move is observed, so any crash point re-runs. `on_each` is called once per move, done or failed."""
    trashed_n, restored_n, errors = 0, 0, []
    for move in moves:
        error = _move_one(move, db, storage)
        if error:
            errors.append(error)
        elif move.to_trash:
            trashed_n += 1
        else:
            restored_n += 1
        on_each()
    return trashed_n, restored_n, errors


def _move_one(move: Move, db: Session, storage: Storage) -> str | None:
    """Move one file and record it; returns why it failed, or None."""
    src, dest = (
        (storage.at(move.src), storage.at_trash(move.dest))
        if move.to_trash
        else (storage.at_trash(move.src), storage.at(move.dest))
    )
    try:
        storage.move(src, dest)
    except StorageError as e:
        # A crash after the move but before the commit leaves the file at its destination already
        if not (storage.exists(dest) and not storage.exists(src)):
            return f"{move.name}: {e}"
    f = db.get(PhotoFile, move.file_id)
    if move.to_trash:
        f.state, f.trash_path, f.trashed_at = FileState.trashed, move.dest, datetime.now()
    else:
        f.state, f.trash_path, f.trashed_at = FileState.present, None, None
    db.commit()
    return None
