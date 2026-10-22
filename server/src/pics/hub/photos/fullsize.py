"""The full-size JPEG of a photo, as it is stored: the camera JPEG, else the one the camera embedded in the RAW.

The stored bytes, never decoded or drawn again: what export gives by default and the loupe zooms into.
The embedded JPEG has no EXIF of its own, so the RAW's orientation, capture time and camera are copied onto it.
"""

from pics.analysis.metadata import extract_tagged_preview, read_metadata_bytes
from pics.storage import Storage


class NoFullSizeJpeg(Exception):
    """There is no JPEG to give: no camera JPEG, and the RAW has none embedded."""


def full_size_jpeg(storage: Storage, jpeg_path: str | None, raw_path: str | None) -> bytes:
    if jpeg_path:
        return storage.read(jpeg_path)
    if not raw_path:
        raise NoFullSizeJpeg
    data = storage.read(raw_path)
    tag = read_metadata_bytes(data).preview_tag
    if not tag:
        raise NoFullSizeJpeg
    return extract_tagged_preview(data, tag)
