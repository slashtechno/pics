"""Camera metadata via exiftool, which reads every RAW format and the in-camera star rating."""

import json
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

# Embedded JPEGs inside RAW files, and the tag exiftool reports each one's size in (Nikon: JpgFromRaw
# is full size). ThumbnailImage breaks the "<tag>Length" pattern.
EMBEDDED_JPEG_TAGS = {
    "JpgFromRaw": "JpgFromRawLength",
    "PreviewImage": "PreviewImageLength",
    "OtherImage": "OtherImageLength",
    "ThumbnailImage": "ThumbnailLength",
}
# What a RAW's embedded JPEG is given back when it is exported on its own: cameras embed it with no EXIF at
# all, so alone it opens sideways and has no date, camera or place.
_CARRIED_TAGS = ["-Orientation", "-DateTimeOriginal", "-SubSecTimeOriginal", "-Make", "-Model", "-SerialNumber", "-GPS:All"]
EXIFTOOL_MISSING = (
    "exiftool isn't installed, and pics reads every photo's metadata with it. Install it with `brew install exiftool` "
    "(macOS), `apt install libimage-exiftool-perl` (Debian, Ubuntu) or from https://exiftool.org, then rerun."
)
_BATCH = 200  # keeps the argv short enough for Windows
_ORIENTATION_AND_EMBEDDED_ARGS = ["-Orientation#", *(f"-{length}" for length in EMBEDDED_JPEG_TAGS.values())]


@dataclass
class Metadata:
    captured_at: datetime | None
    camera: str
    serial: str
    rating: int  # in-camera stars, 0-5; Nikon/Canon write XMP:Rating
    orientation: int
    embedded_tag: str | None  # largest embedded JPEG, for RAW files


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
            *_ORIENTATION_AND_EMBEDDED_ARGS,
            *map(str, batch),
        ]
        result = subprocess.run(args, capture_output=True, text=True)
        # exiftool exits 1 when one file is unreadable but still prints the rest
        for row in json.loads(result.stdout or "[]"):
            out[Path(row["SourceFile"])] = _parse(row)
    return out


def _parse(row: dict) -> Metadata:
    lengths = {tag: row.get(length, 0) or 0 for tag, length in EMBEDDED_JPEG_TAGS.items()}
    best = max(lengths, key=lambda t: lengths[t])
    return Metadata(
        captured_at=_captured_at(row),
        camera=str(row.get("Model", "")),
        serial=str(row.get("SerialNumber", "")),
        rating=max(0, min(5, int(row.get("Rating") or 0))),
        orientation=int(row.get("Orientation") or 1),
        embedded_tag=best if lengths[best] else None,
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


def extract_embedded_jpeg(raw: Path | bytes, tag: str) -> bytes:
    """An embedded JPEG from a RAW file on disk, or from its bytes (piped to exiftool, no temp file)."""
    source, data = ("-", raw) if isinstance(raw, bytes) else (str(raw), None)
    return subprocess.run(["exiftool", "-b", f"-{tag}", source], input=data, capture_output=True, check=True).stdout


def extract_tagged_embedded_jpeg(raw: bytes, tag: str) -> bytes:
    """`extract_embedded_jpeg` with the RAW's orientation, capture time, camera and place copied onto the JPEG.
    The pixels are not decoded or re-encoded. exiftool reads the RAW from a file, so it goes through a temp folder."""
    with tempfile.TemporaryDirectory() as folder:
        source, preview = Path(folder, "raw"), Path(folder, "preview.jpg")
        source.write_bytes(raw)
        preview.write_bytes(extract_embedded_jpeg(source, tag))
        copy = ["exiftool", "-q", "-overwrite_original", "-TagsFromFile", str(source), *_CARRIED_TAGS, str(preview)]
        subprocess.run(copy, capture_output=True, check=True)
        return preview.read_bytes()


def read_metadata_bytes(raw: bytes) -> Metadata:
    args = ["exiftool", "-json", "-fast", *_ORIENTATION_AND_EMBEDDED_ARGS, "-"]
    row = json.loads(subprocess.run(args, input=raw, capture_output=True, check=True).stdout)[0]
    return _parse(row)
