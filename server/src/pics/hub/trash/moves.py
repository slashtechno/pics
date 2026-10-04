"""Execute a plan's moves on the NAS, recording each one as it happens.

Shared by apply (decisions), deleting a gallery, and restoring a deleted one: all three move files
between the photos volume and the trash volume on the owner's behalf. Safe to re-run after a crash at
any point: every move is committed as soon as it is recorded, and a move that happened before the
crash (file found at its destination, source gone) is adopted instead of retried.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from pics.copyparty import Copyparty, CopypartyError
from pics.hub.photos.models import FileState, PhotoFile
from pics.hub.trash.plan import Move


def execute_moves(moves: list[Move], db: Session, copyparty: Copyparty) -> tuple[int, int, list[str]]:
    """Run the moves for real. Returns (trashed, restored, errors); each file's new state is committed
    as soon as its move is observed, so any crash point re-runs."""
    trashed_n, restored_n, errors = 0, 0, []
    for move in moves:
        try:
            copyparty.move(move.src, move.dest)
        except CopypartyError as e:
            # A crash after the move but before the commit leaves the file at its destination already
            if not (copyparty.exists(move.dest) and not copyparty.exists(move.src)):
                errors.append(f"{move.name}: {e}")
                continue
        f = db.get(PhotoFile, move.file_id)
        if move.to_trash:
            f.state, f.trash_path, f.trashed_at = FileState.trashed, move.dest, datetime.now()
            trashed_n += 1
        else:
            f.state, f.trash_path, f.trashed_at = FileState.present, None, None
            restored_n += 1
        db.commit()
    return trashed_n, restored_n, errors
