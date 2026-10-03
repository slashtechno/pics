"""Jersey and bib numbers via OCR (RapidOCR: ONNX, runs on macOS, Linux and ARM alike)."""

import re
import threading

import numpy as np
from PIL import Image, ImageOps

MIN_CONFIDENCE = 0.8
_NUMBER = re.compile(r"#?(\d{1,3})")  # jerseys are 1-2 digits, race bibs up to 3; longer is usually a date or score

_lock = threading.Lock()
_engine = None


def read_numbers(img: Image.Image) -> list[str]:
    global _engine
    with _lock:
        if _engine is None:
            from rapidocr import RapidOCR

            _engine = RapidOCR()
        # The detector misses white digits on some saturated jersey colours in colour input (which
        # colour depends on channel order). Luma with stretched contrast reads them on every colour
        # tested; see docs/importing.md.
        gray = ImageOps.autocontrast(img.convert("L")).convert("RGB")
        result = _engine(np.asarray(gray))
    found = set()
    for text, score in zip(result.txts or (), result.scores or (), strict=True):
        m = _NUMBER.fullmatch(text.strip())
        if m and score >= MIN_CONFIDENCE:
            found.add(m.group(1))  # as printed: "0" and "00" are different jerseys
    return sorted(found, key=lambda n: (int(n), n))
