"""Group consecutive frames into bursts. Pure function; the hub runs it on every photo listing."""

from dataclasses import dataclass
from datetime import datetime

from proofs.analysis.quality import hamming

MAX_GAP_S = 1.5  # frames closer than this from the same camera are one moment
MAX_HASH_DISTANCE = 28  # of 63 bits; above this the scene changed even if the timing fits


@dataclass
class Frame:
    id: int
    serial: str
    captured_at: datetime | None
    dhash: int
    sharpness: float


@dataclass
class Burst:
    ids: list[int]  # in capture order
    best_id: int  # sharpest frame


def group(frames: list[Frame]) -> list[Burst]:
    """Bursts of two or more frames. Photos without a capture time are never grouped."""
    timed = sorted((f for f in frames if f.captured_at), key=lambda f: (f.serial, f.captured_at))
    runs: list[list[Frame]] = []
    for f in timed:
        prev = runs[-1][-1] if runs else None
        if (
            prev
            and prev.serial == f.serial
            and (f.captured_at - prev.captured_at).total_seconds() <= MAX_GAP_S
            and hamming(prev.dhash, f.dhash) <= MAX_HASH_DISTANCE
        ):
            runs[-1].append(f)
        else:
            runs.append([f])
    return [
        Burst(ids=[f.id for f in run], best_id=max(run, key=lambda f: f.sharpness).id) for run in runs if len(run) > 1
    ]
