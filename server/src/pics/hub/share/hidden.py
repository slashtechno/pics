"""The hidden ownership mark: a fingerprint embedded in the image, invisible to the eye.

Guest downloads carry it when an event has "Hidden ownership mark" on. EXIF dies the moment someone
re-uploads a photo to a social network — this is built to survive that: it quantizes the largest
singular value of each DCT'd 4x4 tile of the luminance (Y) channel, every tile repeating the same
17-byte payload, so JPEG recompression, chroma subsampling and mild rescaling leave a majority of
tiles undisturbed. `pics verify <file>` reads the payload back and names the event.

Honest limits: screenshots, printing, and crops break the tile grid this relies on, and an
aggressive downscale that the verify search doesn't guess stays unread. It's evidence, not DRM.

The payload is `pw1-{event id}-{first 8 hex of sha256(folder)}` — re-derivable after `pics reindex`
(the folder comes back, and with it the hash).

The scheme is a re-derivation of the "dwtDctSvd" method from
https://github.com/ShieldMnt/invisible-watermark (MIT): the same quantization on singular values
(SVD of the DCT of each DWT tile), but embedded in luminance — which survives 4:2:0 chroma
subsampling, i.e. every JPEG encoder — rather than chroma, with Hamming matching against known
payloads instead of blind decoding. Not vendored verbatim: the upstream package imports torch for
an unrelated mode we don't use.

Read with `match()`; expect ~0.5s per decode attempt, and up to |SEARCH_LONG_EDGES| attempts.
"""

import hashlib
import io

import cv2
import numpy as np
from PIL import Image
from pywt import dwt2, idwt2

PAYLOAD_LENGTH = 17  # the byte length of a payload, and the fixed bit length the reader decodes at
BLOCK = 4  # the DWT/DCT tile size, in DWT-approximation pixels (so 4 source pixels per side)
SCALE = 36  # quantization step on the tile's largest singular value; upstream default
MIN_PIXELS = 256 * 256  # the tile math needs at least this much image to work with
MATCH_MAX_BITS = 8  # a decoded image matching a known payload at Hamming distance ≤ this is a hit
# Long edges worth trying when a re-uploader resized the photo; the mark's tiles only line up (and
# so only decode) at the pixel grid of whatever size the image was marked at.
SEARCH_LONG_EDGES = (2048, 1920, 1620, 1440, 1350, 1280, 1080, 1024)


def payload_for(event_id: int, folder: str) -> str:
    return f"pw1-{event_id:04x}-{hashlib.sha256(folder.encode()).hexdigest()[:8]}"


def _tiles(frame):
    num = 0
    for i in range(frame.shape[0] // BLOCK):
        for j in range(frame.shape[1] // BLOCK):
            yield num, frame[i * BLOCK : i * BLOCK + BLOCK, j * BLOCK : j * BLOCK + BLOCK]
            num += 1


def embed(jpeg: bytes, payload: str) -> bytes:
    """Stamp `payload` into a rendered JPEG and re-encode; the EXIF from `render()` is kept."""
    if len(payload) != PAYLOAD_LENGTH:
        raise ValueError(f"payload must be {PAYLOAD_LENGTH} bytes, got {len(payload)}")
    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    row, col = img.height, img.width
    if row * col < MIN_PIXELS:
        raise ValueError(f"the image is too small to hold a mark: {col}x{row}")
    bits = list(np.unpackbits(np.frombuffer(payload.encode(), dtype=np.uint8)))
    yuv = cv2.cvtColor(cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR), cv2.COLOR_BGR2YUV)
    fr, fc = (row // 4) * 4, (col // 4) * 4
    ca, (h_det, v_det, d_det) = dwt2(yuv[:fr, :fc, 0], "haar")  # Y only: luminance survives 4:2:0 subsampling
    for num, b in _tiles(ca):
        # cv2.dct misreads non-contiguous slices' strides; copy the 4x4 tile
        fb = np.ascontiguousarray(b, dtype=np.float32)
        u, s, _ = np.linalg.svd(cv2.dct(fb))
        s[0] = (s[0] // SCALE + 0.25 + 0.5 * bits[num % len(bits)]) * SCALE
        b[:, :] = cv2.idct(u @ np.diag(s) @ _)
    yuv[:fr, :fc, 0] = np.clip(idwt2((ca, (h_det, v_det, d_det)), "haar"), 0, 255)
    rgb = cv2.cvtColor(cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR), cv2.COLOR_BGR2RGB)
    exif = img.getexif()
    buf = io.BytesIO()
    # subsampling=0: 4:4:4 — saving at 4:2:0 would average away U/V detail the next read needs
    Image.fromarray(rgb).save(buf, "JPEG", quality=93, subsampling=0, exif=exif.tobytes())
    return buf.getvalue()


def _bits_at(pil_img: Image, width: int, height: int) -> np.ndarray | None:
    """Read the mark's bits at one exact pixel size — the tile grid only aligns at the size the
    image was marked at. Majority-vote bits per index, or None at sizes too small to tile."""
    scaled = pil_img.resize((width, height)) if pil_img.size != (width, height) else pil_img  # bicubic: gentler on the bins
    bgr = cv2.cvtColor(np.asarray(scaled.convert("RGB")), cv2.COLOR_RGB2BGR)
    yuv = cv2.cvtColor(bgr, cv2.COLOR_BGR2YUV)
    fr, fc = (height // 4) * 4, (width // 4) * 4
    if fr * fc < MIN_PIXELS:
        return None
    ca, _ = dwt2(yuv[:fr, :fc, 0], "haar")
    total = PAYLOAD_LENGTH * 8
    ones = np.zeros(total)
    votes = 0
    for num, b in _tiles(ca):
        fb = np.ascontiguousarray(b, dtype=np.float32)
        _, s, _ = np.linalg.svd(cv2.dct(fb))
        ones[num % total] += (s[0] % SCALE) > 0.5 * SCALE
        votes += 1
    return (ones * 2 > votes / total).astype(np.uint8)


def match(jpeg: bytes, expected: list[tuple[str, str]]) -> tuple[str, str, int] | None:
    """Try to read the mark and name its owner. `expected` is [(payload, label), ...] — the known
    events' payloads, which the reader knows a priori. Sizes are tried from the image's own down
    through the SEARCH_LONG_EDGES candidates; a read within MATCH_MAX_BITS of a known payload, and
    closer to it than to any other, is the hit. Returns (label, size, wrong bits) or None."""
    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    expected_bits = [(np.unpackbits(np.frombuffer(p.encode(), dtype=np.uint8)), label) for p, label in expected]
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