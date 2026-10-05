"""Decode a photo once into a small working image, then encode the stored previews from it."""

import io
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from PIL import Image, ImageOps

from pics.analysis.metadata import Metadata, extract_preview, read_metadata_bytes

LARGE_EDGE = 1920  # cull view and face/OCR input
THUMB_EDGE = 400

# PIL refuses to open an image past ~179 Mpx: twice its 89 Mpx "decompression bomb" threshold, a guard
# written for untrusted uploads. What is decoded here is the owner's own file, and a stitched panorama
# can legitimately run to a few hundred Mpx, so the ceiling is raised for these decodes — a file the
# owner shot must never fail to import because of a guard aimed at strangers. `draft()` keeps the
# decode itself small, so a huge file (the importer's full-size decode for jersey OCR is the one
# exception) costs memory in proportion to the reduction, not to the file. Untrusted input keeps its
# own, much stricter policy: hub/share/routes.py caps a guest selfie at 50 Mpx.
MAX_ANALYSIS_PIXELS = 600_000_000


@contextmanager
def _owner_file() -> Iterator[None]:
    """Open and decode past PIL's bomb guard, for as long as the open and its decode run: PIL checks
    the size both at open and at crop, so this has to cover more than the Image.open() call."""
    previous = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_ANALYSIS_PIXELS
    try:
        yield
    finally:
        Image.MAX_IMAGE_PIXELS = previous


def open_embedded(raw: bytes, edge: int | None) -> Image.Image:
    """The full-size JPEG a camera embeds in its RAW file, upright. Used when only the RAW was kept."""
    meta = read_metadata_bytes(raw)
    if not meta.preview_tag:
        raise ValueError("RAW file has no embedded JPEG")
    with _owner_file():
        return _finish(Image.open(io.BytesIO(extract_preview(raw, meta.preview_tag))), meta.orientation, edge)


def open_jpeg(data: bytes, edge: int | None) -> Image.Image:
    with _owner_file():
        return _finish(Image.open(io.BytesIO(data)), None, edge)


def load_working_image(
    jpeg: Path | None, raw: Path | None, meta: Metadata | None, edge: int | None = LARGE_EDGE
) -> Image.Image:
    """The camera JPEG if there is one, else the JPEG embedded in the RAW. Upright, RGB, <= `edge` (None: full size)."""
    try:
        with _owner_file():
            if jpeg:
                img = Image.open(jpeg)
            elif raw and meta and meta.preview_tag:
                img = Image.open(io.BytesIO(extract_preview(raw, meta.preview_tag)))
            else:
                raise ValueError(f"no decodable image for {raw or jpeg}")
            return _finish(img, None if jpeg else (meta.orientation if meta else 1), edge)
    except Image.DecompressionBombError:
        # Past even our own ceiling: say so in the importer's own words rather than PIL's bomb text
        raise ValueError(
            f"{Path(jpeg or raw).name} is bigger than pics' {MAX_ANALYSIS_PIXELS // 1_000_000} Mpx analysis "
            "ceiling; raise MAX_ANALYSIS_PIXELS in pics/analysis/preview.py if it is a real photo"
        ) from None
    return _finish(img, None if jpeg else (meta.orientation if meta else 1), edge)


def _finish(img: Image.Image, raw_orientation: int | None, edge: int | None) -> Image.Image:
    """Decode at the smallest size that still covers `edge`, upright, RGB.

    `raw_orientation` is None for a camera JPEG (it carries its own EXIF orientation); for a JPEG
    embedded in a RAW, pass the RAW's orientation tag, since the embedded one has none.
    """
    if edge:
        # draft() lets libjpeg decode at 1/2, 1/4 or 1/8 scale: much faster than a full decode
        img.draft("RGB", (edge, edge))
    if raw_orientation is None:
        img = ImageOps.exif_transpose(img)
    elif raw_orientation in _ORIENTATION:
        img = img.transpose(_ORIENTATION[raw_orientation])
    img = img.convert("RGB")
    if edge:
        img.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    return img


T = Image.Transpose
_ORIENTATION = {
    2: T.FLIP_LEFT_RIGHT,
    3: T.ROTATE_180,
    4: T.FLIP_TOP_BOTTOM,
    5: T.TRANSPOSE,
    6: T.ROTATE_270,
    7: T.TRANSVERSE,
    8: T.ROTATE_90,
}


def encode_jpeg(img: Image.Image, edge: int | None = None, quality: int = 82) -> bytes:
    if edge:
        img = img.copy()
        img.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()
