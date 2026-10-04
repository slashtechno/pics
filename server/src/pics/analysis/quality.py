"""Cheap per-photo quality signals: exposure, sharpness, and a perceptual hash for bursts."""

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

# Exposure: share of pixels crushed to black or blown to white, on 0-255 luma.
DARK_LEVEL, BRIGHT_LEVEL = 16, 245
UNDER_MEAN, OVER_MEAN = 55, 200  # mean luma beyond these is suspicious on its own
CLIP_SHARE = 0.25  # flag when a quarter of the frame is clipped
SHARPNESS_EDGE = 1024  # measure at one fixed size so scores compare across photos


@dataclass
class Quality:
    exposure: str  # "ok" | "under" | "over"
    mean_luma: float
    dark_share: float
    bright_share: float
    sharpness: float  # variance of the Laplacian; higher is sharper. Only meaningful within a burst.
    dhash: int  # 63-bit difference hash; small Hamming distance means a near-identical frame


def measure(img: Image.Image, face_boxes: list[tuple[float, float, float, float]] = ()) -> Quality:
    gray = np.asarray(img.convert("L"))
    mean = float(gray.mean())
    dark = float((gray <= DARK_LEVEL).mean())
    bright = float((gray >= BRIGHT_LEVEL).mean())
    subject = _face_luma(gray, face_boxes)
    if subject is not None and subject >= UNDER_MEAN:
        # The people are properly lit: a night flash shot reads as mostly black frame-wide, but that
        # background is what the flash didn't reach, not an exposure error.
        exposure = "over" if (mean > OVER_MEAN or bright > CLIP_SHARE) else "ok"
    elif (subject if subject is not None else mean) < UNDER_MEAN and dark > CLIP_SHARE:
        exposure = "under"
    elif mean > OVER_MEAN or bright > CLIP_SHARE:
        exposure = "over"
    else:
        exposure = "ok"
    return Quality(exposure, mean, dark, bright, _sharpness(gray, face_boxes), dhash(img))


def _face_luma(gray: np.ndarray, face_boxes) -> float | None:
    """Mean luma inside the faces; the exposure that matters is on the people. None when no face is big
    enough to measure (the same minimum _sharpness uses)."""
    h, w = gray.shape
    areas = [gray[int(y * h) : int((y + bh) * h), int(x * w) : int((x + bw) * w)] for x, y, bw, bh in face_boxes]
    areas = [a for a in areas if a.size >= 400]
    if not areas:
        return None
    return float(np.mean([a.mean() for a in areas]))


def _sharpness(gray: np.ndarray, face_boxes) -> float:
    """Sharpest face if there are any (focus on people matters most), else the whole frame."""
    scale = SHARPNESS_EDGE / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    h, w = small.shape
    crops = [small[int(y * h) : int((y + bh) * h), int(x * w) : int((x + bw) * w)] for x, y, bw, bh in face_boxes]
    crops = [c for c in crops if c.size >= 400] or [small]
    return max(float(cv2.Laplacian(c, cv2.CV_64F).var()) for c in crops)


def dhash(img: Image.Image) -> int:
    small = np.asarray(img.convert("L").resize((9, 8), Image.Resampling.BILINEAR), dtype=np.int16)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    # drop the 64th bit so the value fits SQLite's signed 64-bit INTEGER
    return int(sum(1 << i for i, b in enumerate(bits[:63]) if b))


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()
