"""What the hub and the importer need from wherever photos are kept, and the rules every backend keeps.

A backend is handed full paths like `/photos/2026-10-03 Game/DSC_0001.JPG`. The database never holds one: it
stores paths relative to a volume (`2026-10-03 Game/DSC_0001.JPG`), and `at`, `at_trash` and `relative` are the
only places the volume's name is added or removed. So renaming a volume changes configuration, never data.
To add a backend, see "Adding a backend" in docs/storage.md.
"""

import posixpath
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

# Uploads land in this folder of a volume, are verified there, and only then move into place. The hub sweeps
# out what interrupted uploads leave behind.
INCOMING = "_incoming"


class StorageError(Exception):
    pass


@dataclass(frozen=True)
class StoredFile:
    name: str
    size: int
    mtime: float  # unix seconds


@dataclass(frozen=True)
class Upload:
    path: str  # where it was stored; differs from the requested path when the name was taken
    checksum: str  # in the backend's own format: compare it with `new_checksum()` over the local bytes


class Checksum(Protocol):
    """The part of a hashlib hash the importer uses."""

    def update(self, data: bytes, /) -> None: ...
    def hexdigest(self) -> str: ...


def join(*parts: str) -> str:
    return "/" + "/".join(p.strip("/") for p in parts if p.strip("/"))


class Storage(ABC):
    """The photos volume (`root`) and the trash volume (`trash_root`).

    The pics account may create, read and move files under `root` but never overwrite or delete them.
    Only `trash_root` allows delete. A backend that cannot offer that must say what it offers instead.
    """

    def __init__(self, root: str, trash_root: str, mount: Path | None = None):
        self.root = root
        self.trash_root = trash_root
        self.mount = mount  # a local folder where `root` is visible, if any

    # Between the database's relative paths and the full paths a backend takes

    def at(self, relative: str) -> str:
        """The full path of a file or folder on the photos volume."""
        return join(self.root, relative)

    def at_trash(self, relative: str) -> str:
        """The full path of a file or folder on the trash volume."""
        return join(self.trash_root, relative)

    def relative(self, path: str) -> str:
        """A photos-volume path as the database stores it: without the volume."""
        prefix = self.root.rstrip("/") + "/"
        if not path.startswith(prefix):
            raise StorageError(f"{path} is not on the photos volume {self.root}")
        return path.removeprefix(prefix)

    # What a backend implements

    @abstractmethod
    def new_checksum(self) -> Checksum:
        """A fresh hash in the format `upload()` reports, so the importer can hash a local file in one read."""

    @abstractmethod
    def list_files(self, folder: str) -> list[StoredFile]:
        """Files directly in `folder`. A missing folder is empty."""

    @abstractmethod
    def walk(self, folder: str) -> Iterator[tuple[str, int]]:
        """(path, size) of every file under `folder`, however deep."""

    @abstractmethod
    def can_list(self, folder: str) -> bool:
        """Whether this account may see `folder`. A wrong password may look like a missing folder."""

    @abstractmethod
    def upload(self, local: Path, dest_path: str) -> Upload:
        """Store a file, creating folders. Never overwrites: a taken name gets a different one."""

    @abstractmethod
    def stream(self, path: str) -> AbstractContextManager[Iterator[bytes]]:
        """The file's bytes in chunks."""

    @abstractmethod
    def move(self, src: str, dest: str) -> None:
        """Creates missing folders. Raises if `dest` exists."""

    @abstractmethod
    def _delete(self, path: str) -> None:
        """Delete a file, already checked to be under `trash_root`. A file that is already gone is not an error."""

    # Shared, so no backend can skip them

    def delete(self, path: str) -> None:
        """Only the trash volume allows delete; `..` can't be used to leave it."""
        clean = posixpath.normpath(path)
        if not clean.startswith(self.trash_root.rstrip("/") + "/"):
            raise StorageError(f"refusing to delete outside the trash volume: {path}")
        self._delete(clean)

    def size(self, path: str) -> int | None:
        """The file's size in bytes, or None if it isn't there."""
        folder, _, name = path.rpartition("/")
        return next((f.size for f in self.list_files(folder) if f.name == name), None)

    def exists(self, path: str) -> bool:
        return self.size(path) is not None

    def read(self, path: str) -> bytes:
        with self.stream(path) as chunks:
            return b"".join(chunks)

    def download(self, path: str, local: Path) -> None:
        """Copy a stored file to a local path, creating its folders."""
        local.parent.mkdir(parents=True, exist_ok=True)
        with self.stream(path) as chunks, local.open("wb") as f:
            for chunk in chunks:
                f.write(chunk)

    def stored_checksum(self, path: str) -> str:
        """The checksum of a file already stored, to compare with a local one."""
        h = self.new_checksum()
        with self.stream(path) as chunks:
            for chunk in chunks:
                h.update(chunk)
        return h.hexdigest()

    def stored_path(self, local: Path) -> str | None:
        """Where a local file is stored already (relative to the photos volume), if it sits inside `mount`: it is
        indexed in place, not uploaded."""
        if self.mount and local.resolve().is_relative_to(self.mount.resolve()):
            return local.resolve().relative_to(self.mount.resolve()).as_posix()
        return None
