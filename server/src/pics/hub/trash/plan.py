"""Turn cull decisions into file moves. Pure: no I/O, so it's easy to test and to show before acting."""

from dataclasses import dataclass
from pathlib import PurePosixPath

from pics.hub.photos.models import Decision, FileState, Photo, PhotoFile

# Which file kinds each decision sends to the trash
DROPS: dict[Decision, set[str]] = {
    Decision.undecided: set(),
    Decision.keep_both: set(),
    Decision.keep_jpeg: {"raw"},
    Decision.keep_raw: {"jpeg"},
    Decision.reject: {"jpeg", "raw"},
}


@dataclass
class Move:
    file_id: int
    name: str
    size: int
    src: str  # relative to the volume it leaves: the photos volume, or the trash volume when restoring
    dest: str  # relative to the volume it enters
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


def keeps_something(photo: Photo) -> bool:
    """A "keep" decision must leave at least one file; the API refuses e.g. "JPEG only" on a RAW-only photo."""
    if photo.decision == Decision.reject:
        return True
    return any(f.kind not in DROPS[photo.decision] for f in photo.files if f.state != FileState.deleted)


def trash_path(f: PhotoFile) -> str:
    # Mirror the folder inside the trash volume, and prefix the file id so two files can never collide.
    folder, _, name = f.path.rpartition("/")
    return str(PurePosixPath(folder) / f"{f.id}-{name}")


def make_plan(photos: list[Photo]) -> Plan:
    moves, waiting = [], 0
    for photo in photos:
        if not keeps_something(photo):
            continue  # never strip a kept photo of its only file
        files = [f for f in photo.files if f.state != FileState.deleted]
        # A file the decision KEEPS is still uploading: hold the whole photo's moves. Trashing its other
        # file now could leave the photo with nothing if the kept file never arrives (dropped or purged).
        held = any(f.state == FileState.pending and f.kind not in DROPS[photo.decision] for f in files)
        for f in files:
            drop = f.kind in DROPS[photo.decision]
            if f.state == FileState.pending:
                waiting += 1
            elif drop and f.state == FileState.present and not held:
                moves.append(Move(f.id, f.name, f.size, f.path, trash_path(f), True))
            elif not drop and f.state == FileState.trashed:
                moves.append(Move(f.id, f.name, f.size, f.trash_path, f.path, False))
    return Plan(moves, waiting)
