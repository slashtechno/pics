"""Which file a photo is seen through, decided in one place.

Viewing, sharing, exporting and re-measuring a photo all want "its picture": the camera JPEG, else the JPEG
embedded in the RAW (`analysis.preview.choose_source`). Only a file still on the photos volume counts; a
trashed one is on the trash volume, and what a viewer sees must not depend on where it happens to be.
"""

from PIL import Image

from pics.analysis.metadata import extract_tagged_embedded_jpeg, read_metadata_bytes
from pics.analysis.preview import Source, choose_source, open_embedded, open_jpeg
from pics.hub.photos.models import FileState, Photo, PhotoFile
from pics.storage import Storage


class NoSource(Exception):
    """The photo has no JPEG or RAW left on the photos volume."""


def usable(photo: Photo, kind: str) -> PhotoFile | None:
    """The photo's file of this kind, if it is still on the photos volume."""
    f = photo.file(kind)
    return f if f and f.state == FileState.present else None


def _read(photo: Photo, kind: str, storage: Storage) -> bytes:
    return storage.read(storage.at(usable(photo, kind).path))


def best_source(photo: Photo) -> Source | None:
    return choose_source(usable(photo, "jpeg") is not None, usable(photo, "raw") is not None)


def open_best(photo: Photo, storage: Storage, edge: int | None) -> tuple[Image.Image, Source]:
    """The photo's picture, upright and no larger than `edge` (None: full size), with where it came from."""
    source = best_source(photo)
    if source == "camera_jpeg":
        return open_jpeg(_read(photo, "jpeg", storage), edge), source
    if source == "raw_embedded":
        return open_embedded(_read(photo, "raw", storage), edge), source
    raise NoSource(photo.stem)


def best_jpeg_file(photo: Photo, storage: Storage) -> tuple[bytes, Source]:
    """The photo's picture as a JPEG file, its pixels untouched: the camera file itself, or the RAW's embedded
    JPEG with the RAW's orientation, capture time, camera and place copied onto it (it has none of its own)."""
    source = best_source(photo)
    if source == "camera_jpeg":
        return _read(photo, "jpeg", storage), source
    if source == "raw_embedded":
        data = _read(photo, "raw", storage)
        return extract_tagged_embedded_jpeg(data, read_metadata_bytes(data).embedded_tag), source
    raise NoSource(photo.stem)
