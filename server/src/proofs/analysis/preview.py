"""Decode a photo once into a small working image, then encode the stored previews from it."""

import io
from pathlib import Path

from PIL import Image, ImageOps

from proofs.analysis.metadata import Metadata, extract_preview

LARGE_EDGE = 1920  # cull view and face/OCR input
THUMB_EDGE = 400


def load_working_image(jpeg: Path | None, raw: Path | None, meta: Metadata | None) -> Image.Image:
    """The camera JPEG if there is one, else the JPEG embedded in the RAW. Upright, RGB, <= LARGE_EDGE."""
    if jpeg:
        img = Image.open(jpeg)
    elif raw and meta and meta.preview_tag:
        img = Image.open(io.BytesIO(extract_preview(raw, meta.preview_tag)))
    else:
        raise ValueError(f"no decodable image for {raw or jpeg}")
    # draft() lets libjpeg decode at 1/2, 1/4 or 1/8 scale: much faster than a full decode
    img.draft("RGB", (LARGE_EDGE, LARGE_EDGE))
    if jpeg:
        img = ImageOps.exif_transpose(img)
    elif meta and meta.orientation in _ORIENTATION:
        # embedded RAW previews carry no orientation tag; the RAW's own tag applies
        img = img.transpose(_ORIENTATION[meta.orientation])
    img = img.convert("RGB")
    img.thumbnail((LARGE_EDGE, LARGE_EDGE), Image.Resampling.LANCZOS)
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
