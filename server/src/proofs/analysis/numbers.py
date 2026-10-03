"""Jersey and bib numbers via OCR (RapidOCR: ONNX, runs on macOS, Linux and ARM alike).

Two passes, merged: one over the whole frame (finds players facing away, with no face), and one
per torso below each detected face, cut from the full-resolution photo. Jersey fonts are stylised
and a general text model misses most of them in a wide shot; a crop with one big number in it is
far easier. Measured on real game photos in docs/importing.md; `scripts/ocr_benchmark.py` reruns it.
"""

import re
import threading

import numpy as np
from PIL import Image, ImageOps

from proofs.analysis.faces import Face

MIN_CONFIDENCE = 0.8
_NUMBER = re.compile(r"#?(\d{1,3})")  # jerseys are 1-2 digits, race bibs up to 3; longer is usually a date or score
# The torso, in the face's own frame (units of face width/height from the face centre): from just
# under the chin to about the waist. Positioned per face, so it follows the person, not the frame.
TORSO_HALF_WIDTH, TORSO_TOP, TORSO_BOTTOM = 1.7, 0.6, 4.0
LEVEL_BELOW_DEGREES = 10  # straighten crops of faces tilted more than this (tilted camera, leaning player)
CROP_EDGE = 960

_lock = threading.Lock()
_engine = None


def read_numbers(img: Image.Image, full: Image.Image | None = None, faces: list[Face] = ()) -> list[str]:
    """`img` is the working image; `full` the full-resolution photo for torso crops (defaults to `img`)."""
    found = _ocr(img)
    full = full or img
    for crop in torso_crops(full, faces):
        found |= _ocr(crop)
    return sorted(found, key=lambda n: (int(n), n))


def torso_crops(full: Image.Image, faces: list[Face]) -> list[Image.Image]:
    W, H = full.size
    crops = []
    for face in faces:
        x, y, w, h = face.box
        cx, cy, fw, fh = (x + w / 2) * W, (y + h / 2) * H, w * W, h * H
        reach = TORSO_BOTTOM * fh + fw  # enough room around the face for the torso at any tilt
        region = full.crop((int(cx - reach), int(cy - reach), int(cx + reach), int(cy + reach)))
        if abs(face.roll) > LEVEL_BELOW_DEGREES:
            region = region.rotate(face.roll, resample=Image.Resampling.BILINEAR)  # face upright, centred
        c = reach  # face centre within `region`
        torso = region.crop(
            (
                int(c - TORSO_HALF_WIDTH * fw),
                int(c + TORSO_TOP * fh),
                int(c + TORSO_HALF_WIDTH * fw),
                int(c + TORSO_BOTTOM * fh),
            )
        )
        if torso.getbbox() is None:
            continue  # entirely outside the frame (face at the bottom edge)
        torso.thumbnail((CROP_EDGE, CROP_EDGE))
        crops.append(torso)
    return crops


def _ocr(img: Image.Image) -> set[str]:
    global _engine
    # The detector misses white digits on some saturated jersey colours in colour input (which
    # colour depends on channel order). Luma with stretched contrast reads them on every colour tested.
    gray = np.asarray(ImageOps.autocontrast(img.convert("L")).convert("RGB"))
    with _lock:
        if _engine is None:
            from rapidocr import RapidOCR

            _engine = RapidOCR()
        result = _engine(gray)
    found = set()
    for text, score in zip(result.txts or (), result.scores or (), strict=True):
        m = _NUMBER.fullmatch(text.strip())
        if m and score >= MIN_CONFIDENCE:
            found.add(m.group(1))  # as printed: "0" and "00" are different jerseys
    return found
