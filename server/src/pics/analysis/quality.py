"""Cheap per-photo quality signals: exposure, sharpness, and a perceptual hash for bursts."""

from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

# Exposure: share of pixels crushed to black or blown to white, on 0-255 luma.
DARK_LEVEL, BRIGHT_LEVEL = 16, 245
UNDER_MEAN, OVER_MEAN = 55, 200  # mean luma beyond these is suspicious on its own
CLIP_SHARE = 0.25  # flag when a quarter of the frame is clipped
SHARPNESS_EDGE = 1024  # sharpness is measured at one fixed size, so frames of a burst compare fairly
MIN_CROP_PX = 400  # a face crop with fewer pixels is too small to measure


@dataclass
class Quality:
    exposure: str  # "ok" | "under" | "over"
    mean_luma: float
    sharpness: float  # variance of the Laplacian; higher is sharper. Only used to pick the best frame of a burst.
    dhash: int  # 63-bit difference hash; small Hamming distance means a near-identical frame


def measure(img: Image.Image, face_boxes: Sequence[tuple[float, float, float, float]] = ()) -> Quality:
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
    return Quality(exposure, mean, _sharpness(gray, face_boxes), dhash(img))


def _face_luma(gray: np.ndarray, face_boxes) -> float | None:
    """Mean luma inside the faces; the exposure that matters is on the people. None when no face is big
    enough to measure."""
    areas = _face_crops(gray, face_boxes)
    return float(np.mean([a.mean() for a in areas])) if areas else None


def _face_crops(gray: np.ndarray, face_boxes) -> list[np.ndarray]:
    """The faces big enough to measure, cut from `gray` (boxes are fractions of the frame)."""
    h, w = gray.shape
    crops = [gray[int(y * h) : int((y + bh) * h), int(x * w) : int((x + bw) * w)] for x, y, bw, bh in face_boxes]
    return [c for c in crops if c.size >= MIN_CROP_PX]


def _sharpness(gray: np.ndarray, face_boxes) -> float:
    """Sharpest face if there are any (focus on people matters most), else the whole frame."""
    scale = SHARPNESS_EDGE / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    crops = _face_crops(small, face_boxes) or [small]
    return max(float(cv2.Laplacian(c, cv2.CV_64F).var()) for c in crops)


def dhash(img: Image.Image) -> int:
    small = np.asarray(img.convert("L").resize((9, 8), Image.Resampling.BILINEAR), dtype=np.int16)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    # drop the 64th bit so the value fits SQLite's signed 64-bit INTEGER
    return int(sum(1 << i for i, b in enumerate(bits[:63]) if b))


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()
