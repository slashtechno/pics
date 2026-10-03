"""Turn cull decisions into file moves. Pure: no I/O, so it's easy to test and to show before acting."""

from dataclasses import dataclass

from proofs.copyparty import join
from proofs.hub.photos.models import Decision, FileState, Photo, PhotoFile

TRASH = "_trash"


@dataclass
class Move:
    file_id: int
    name: str
    size: int
    src: str
    dest: str
    to_trash: bool  # False: restoring from trash


@dataclass
class Plan:
    moves: list[Move]
    waiting: int  # files still uploading; decided again on the next apply

    @property
    def trash_count(self) -> int:
        return sum(m.to_trash for m in self.moves)

    @property
    def restore_count(self) -> int:
        return sum(not m.to_trash for m in self.moves)


def wants_trash(decision: Decision, kind: str) -> bool:
    if decision == Decision.reject:
        return True
    return decision == Decision.keep_jpeg and kind == "raw"


def trash_path(root: str, f: PhotoFile) -> str:
    # Mirror the folder under _trash, and prefix the file id so two files can never collide.
    rel = f.path.removeprefix(root).lstrip("/")
    folder, _, name = rel.rpartition("/")
    return join(root, TRASH, folder, f"{f.id}-{name}")


def make_plan(photos: list[Photo], root: str) -> Plan:
    moves, waiting = [], 0
    for photo in photos:
        if photo.decision == Decision.keep_jpeg and not photo.file("jpeg"):
            continue  # never strip the only copy; the API also refuses this decision
        for f in photo.files:
            trash = wants_trash(photo.decision, f.kind)
            if f.state == FileState.pending:
                waiting += 1
            elif trash and f.state == FileState.present:
                moves.append(Move(f.id, f.name, f.size, f.path, trash_path(root, f), True))
            elif not trash and f.state == FileState.trashed:
                moves.append(Move(f.id, f.name, f.size, f.trash_path, f.path, False))
    return Plan(moves, waiting)
