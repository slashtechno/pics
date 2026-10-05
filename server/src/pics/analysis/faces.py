"""Face detection and 512-d identity embeddings (insightface buffalo_l, non-commercial model terms).

The importer embeds every face; the hub embeds one selfie per search. Both must use this
module so the embeddings are comparable.
"""

import math
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = "buffalo_l"
# Detector input sizes, run together and merged. 1024 finds small faces in a wide sports shot; 320
# finds the face in a small, close-up selfie, which 1024 upscales until the detector misses it.
DET_SIZES = [(320, 320), (1024, 1024)]
MIN_FACE_PX = 32  # smaller faces give embeddings too noisy to match on
MATCH_SIMILARITY = 0.45  # cosine similarity for "same person"; buffalo_l's usual cut-off is 0.4-0.5

_lock = threading.Lock()
_app = None


@dataclass
class Face:
    box: tuple[float, float, float, float]  # x, y, w, h as fractions of the image
    score: float
    embedding: np.ndarray  # float32[512], L2-normalised
    roll: float = 0.0  # head tilt in degrees from the eye line; positive = turned clockwise in the image


def _model(models_dir: Path):
    global _app
    if _app is None:
        # slow import; only pay it when faces are needed
        from insightface.app import FaceAnalysis

        app = FaceAnalysis(
            name=MODEL,
            root=str(models_dir),
            allowed_modules=["detection", "recognition"],
            providers=["CPUExecutionProvider"],
        )
        app.prepare(ctx_id=-1, det_size=DET_SIZES)
        _app = app
    return _app


def detect(img: Image.Image, models_dir: Path) -> list[Face]:
    bgr = np.asarray(img.convert("RGB"))[:, :, ::-1]
    with _lock:
        found = _model(models_dir).get(bgr)
    w, h = img.size
    faces = []
    for f in found:
        x1, y1, x2, y2 = (float(v) for v in f.bbox)
        # Clip to the frame. Boxes overshoot at the edges, and on a wide shot the detector invents a
        # large one covering half the picture; every crop and luma below is computed from this box, so
        # an unclipped one reaches far past the image.
        x1, y1, x2, y2 = max(x1, 0.0), max(y1, 0.0), min(x2, float(w)), min(y2, float(h))
        if min(x2 - x1, y2 - y1) < MIN_FACE_PX:
            continue
        box = (x1 / w, y1 / h, (x2 - x1) / w, (y2 - y1) / h)
        (lx, ly), (rx, ry) = f.kps[0], f.kps[1]  # landmarks: left eye, right eye, nose, mouth corners
        roll = math.degrees(math.atan2(ry - ly, rx - lx))
        faces.append(Face(box, float(f.det_score), f.normed_embedding.astype(np.float32), roll))
    return faces


def largest(faces: list[Face]) -> Face | None:
    return max(faces, key=lambda f: f.box[2] * f.box[3], default=None)
