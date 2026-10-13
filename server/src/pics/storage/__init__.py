"""Where photos are kept. Everything outside this package talks to `Storage`, never to a backend."""

from pathlib import Path

from pics.config import CopypartySettings
from pics.storage.base import Checksum, Storage, StorageError, StoredFile, Upload, join
from pics.storage.copyparty import Copyparty

__all__ = ["Checksum", "Storage", "StorageError", "StoredFile", "Upload", "join", "open_storage"]


def open_storage(settings: CopypartySettings, mount: Path | None = None, strict: bool = False) -> Storage:
    """The one place a backend is chosen. Copyparty is the only one today."""
    return Copyparty(settings, mount, strict=strict)
