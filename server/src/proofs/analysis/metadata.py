"""Camera metadata via exiftool, which reads every RAW format and the in-camera star rating."""

import json
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# Embedded JPEGs inside RAW files, largest usually first. Nikon: JpgFromRaw is full size.
PREVIEW_TAGS = ["JpgFromRaw", "PreviewImage", "OtherImage", "ThumbnailImage"]
_BATCH = 200  # keeps the argv short enough for Windows


@dataclass
class Metadata:
    captured_at: datetime | None
    camera: str
    serial: str
    rating: int  # in-camera stars, 0-5; Nikon/Canon write XMP:Rating
    orientation: int
    preview_tag: str | None  # largest embedded JPEG, for RAW files


def read_metadata(paths: list[Path]) -> dict[Path, Metadata]:
    out: dict[Path, Metadata] = {}
    for i in range(0, len(paths), _BATCH):
        batch = paths[i : i + _BATCH]
        # No global -n: it would turn SubSecTimeOriginal "038" into 38 (.38 s instead of .038 s)
        args = [
            "exiftool",
            "-json",
            "-fast",
            "-DateTimeOriginal",
            "-SubSecTimeOriginal",
            "-Model",
            "-SerialNumber",
            "-Rating",
            "-Orientation#",
        ]
        args += [f"-{t}Length" for t in PREVIEW_TAGS] + [str(p) for p in batch]
        result = subprocess.run(args, capture_output=True, text=True)
        # exiftool exits 1 when one file is unreadable but still prints the rest
        for row in json.loads(result.stdout or "[]"):
            out[Path(row["SourceFile"])] = _parse(row)
    return out


def _parse(row: dict) -> Metadata:
    lengths = {t: row.get(f"{t}Length", 0) or 0 for t in PREVIEW_TAGS}
    best = max(lengths, key=lambda t: lengths[t])
    return Metadata(
        captured_at=_captured_at(row),
        camera=str(row.get("Model", "")),
        serial=str(row.get("SerialNumber", "")),
        rating=max(0, min(5, int(row.get("Rating") or 0))),
        orientation=int(row.get("Orientation") or 1),
        preview_tag=best if lengths[best] else None,
    )


def _captured_at(row: dict) -> datetime | None:
    raw = row.get("DateTimeOriginal")
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.strptime(raw[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None
    # SubSecTimeOriginal "38" means .38 s; bursts need it to order frames within a second
    subsec = str(row.get("SubSecTimeOriginal") or "").strip()
    if subsec.isdigit():
        dt = dt.replace(microsecond=int(subsec.ljust(6, "0")[:6]))
    return dt


def extract_preview(raw: Path, tag: str) -> bytes:
    return subprocess.run(["exiftool", "-b", f"-{tag}", str(raw)], capture_output=True, check=True).stdout
