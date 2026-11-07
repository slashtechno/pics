"""The hidden ownership mark: which photos get marked, what the fingerprint says, how to verify it.

Pixel math is `stegmath.py`; behavior edits go here. The mark survives recompression and resizing,
not screenshots or crops (docs/security.md). Tests: tests/test_hidden_mark.py.
"""

import io

import cv2
import numpy as np
from PIL import Image

from pics.hub.share import stegmath

PAYLOAD_LENGTH = 32  # bytes; the fixed bit length `match` reads at (= 256 bits). Longer ones were not needed, not tried
MATCH_MAX_BITS = 8  # a read within this many bits of a known payload, and closer than any other, is a hit
# Long edges worth trying when a re-uploader resized the photo; the mark's tiles only align (and so
# only read back) at the pixel grid of whatever size the image was marked at.
SEARCH_LONG_EDGES = (2048, 2400, 1920, 1620, 1440, 1350, 1280, 1080, 1024)


class MarkError(ValueError):
    """The mark can't say what the owner asked: told to the owner, never worked around."""


def payload_for(artist: str) -> bytes:
    """What the mark says: the Artist name, the same text the © tag carries, padded to the fixed length."""
    name = artist.strip().encode()
    if not name:
        raise MarkError("Set an Artist name in Settings first: the hidden mark says it")
    if len(name) > PAYLOAD_LENGTH:
        raise MarkError(f"The Artist name is {len(name)} bytes; the hidden mark holds at most {PAYLOAD_LENGTH}")
    return name.ljust(PAYLOAD_LENGTH)


def embed(jpeg: bytes, payload: bytes) -> bytes:
    """Stamp `payload` into a rendered JPEG and re-encode; the EXIF from `render()` is kept."""
    if len(payload) != PAYLOAD_LENGTH:
        raise ValueError(f"payload must be {PAYLOAD_LENGTH} bytes, got {len(payload)}")
    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    bgr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
    bits = list(np.unpackbits(np.frombuffer(payload, dtype=np.uint8)))
    rgb = cv2.cvtColor(stegmath.stamp(bgr, bits), cv2.COLOR_BGR2RGB)
    exif = img.getexif()
    buf = io.BytesIO()
    # subsampling=0: 4:4:4 — saving at 4:2:0 would average away detail a later read might need
    Image.fromarray(rgb).save(buf, "JPEG", quality=93, subsampling=0, exif=exif.tobytes())
    return buf.getvalue()


def match(jpeg: bytes, expected: list[tuple[bytes, str]]) -> tuple[str, str, int] | None:
    """Try to read the mark and name its owner. `expected` is [(payload, label), ...] — the payloads
    worth looking for, which the reader knows a priori. Sizes are tried from the image's own down
    through the SEARCH_LONG_EDGES candidates; a read within MATCH_MAX_BITS of a known payload, and
    closer to it than to any other, is the hit. Returns (label, size, wrong bits) or None."""
    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    expected_bits = [(np.unpackbits(np.frombuffer(p, dtype=np.uint8)), label) for p, label in expected]
    own_long = max(img.size)
    for long_edge in (own_long,) + tuple(e for e in SEARCH_LONG_EDGES if e != own_long):
        f = long_edge / own_long
        width, height = round(img.width * f), round(img.height * f)
        bits = _bits_at(img, width, height)
        if bits is None:
            return None  # smaller than the mark can live in; nothing further will help
        wrong, label = min((int((bits != want).sum()), label) for want, label in expected_bits)
        if wrong <= MATCH_MAX_BITS:
            return label, f"{width}x{height}", wrong
    return None


def _bits_at(pil_img: Image.Image, width: int, height: int) -> np.ndarray | None:
    """Read the mark's bits at one exact pixel size — the tile grid only aligns at the size the
    image was marked at."""
    scaled = pil_img.resize((width, height)) if pil_img.size != (width, height) else pil_img  # bicubic: gentler on the bins
    bgr = cv2.cvtColor(np.asarray(scaled.convert("RGB")), cv2.COLOR_RGB2BGR)
    return stegmath.read(bgr, PAYLOAD_LENGTH * 8)