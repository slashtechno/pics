"""Turn cull decisions into file moves. Pure: no I/O, so it's easy to test and to show before acting."""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath

from sqlalchemy import exists

from pics.hub.photos.models import Decision, FileState, Photo, PhotoFile

# Which file kinds each decision sends to the trash
DROPS: dict[Decision, set[str]] = {
    Decision.undecided: set(),
    Decision.keep_both: set(),
    Decision.keep_jpeg: {"raw"},
    Decision.keep_raw: {"jpeg"},
    Decision.reject: {"jpeg", "raw"},
}


def token_of(items: Iterable[str]) -> str:
    """A short name for a set of things the owner was shown, sent back with the confirmation."""
    return hashlib.sha256(",".join(sorted(items)).encode()).hexdigest()[:16]


@dataclass
class Move:
    photo_id: int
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

    @property
    def token(self) -> str:
        """Names exactly which files move which way, so a confirmation can't match a different plan with the same counts."""
        return token_of(f"{m.file_id}{'>' if m.to_trash else '<'}" for m in self.moves)

    @property
    def restoring(self) -> list[int]:
        """The photos with a file coming back, so the owner can see which and take one back."""
        return sorted({m.photo_id for m in self.moves if not m.to_trash})


def keeps_something(photo: Photo) -> bool:
    """A "keep" decision must leave at least one file; the API refuses e.g. "JPEG only" on a RAW-only photo."""
    if photo.decision == Decision.reject:
        return True
    return any(f.kind not in DROPS[photo.decision] for f in photo.files if f.state != FileState.deleted)


LIVE_STATES = (FileState.pending, FileState.present)  # a file that is on the NAS, or on its way there


def in_trash(photo: Photo) -> bool:
    """Nothing of it is left on the NAS. Such a photo is frozen (the one thing to do with it is restore it) and is not
    counted in an event's figures. `live_photo()` is the same rule for a query; the web's `isInTrash` is the same again."""
    return not any(f.state in LIVE_STATES for f in photo.files)


def live_photo():
    """SQL for "not `in_trash`": the photos an event's figures count."""
    return exists().where(PhotoFile.photo_id == Photo.id, PhotoFile.state.in_(LIVE_STATES))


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
                moves.append(Move(photo.id, f.id, f.name, f.size, f.path, trash_path(f), True))
            elif not drop and f.state == FileState.trashed:
                moves.append(Move(photo.id, f.id, f.name, f.size, f.trash_path, f.path, False))
    return Plan(moves, waiting)
