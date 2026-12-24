"""Find photos in a folder and pair each RAW with its camera JPEG."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path

JPEG_EXTS = {".jpg", ".jpeg"}
RAW_EXTS = {".nef", ".nrw", ".cr2", ".cr3", ".arw", ".raf", ".rw2", ".orf", ".dng"}


@dataclass
class PhotoPair:
    stem: str
    jpeg: Path | None
    raw: Path | None

    @property
    def files(self) -> list[tuple[str, Path]]:
        return [(kind, p) for kind, p in (("jpeg", self.jpeg), ("raw", self.raw)) if p]


def find_pairs(folder: Path) -> list[PhotoPair]:
    """RAW+JPEG with the same name in the same folder become one photo. Hidden files and folders are skipped.
    A second file of the same kind (A.DNG beside A.NEF) is a photo of its own, never dropped. The last by name is the
    one paired, on every run: a re-import recognises a photo by its pair."""
    groups: dict[tuple[Path, str], dict[str, list[Path]]] = defaultdict(lambda: {"jpeg": [], "raw": []})
    for p in sorted(folder.rglob("*")):
        if not p.is_file():
            continue
        if any(part.startswith(".") for part in p.relative_to(folder).parts):
            continue
        ext = p.suffix.lower()
        kind = "jpeg" if ext in JPEG_EXTS else "raw" if ext in RAW_EXTS else None
        if kind:
            groups[(p.parent, p.stem.lower())][kind].append(p)
    return [
        PhotoPair(stem=(jpeg or raw).stem, jpeg=jpeg, raw=raw)
        for g in groups.values()
        for jpeg, raw in zip_longest(reversed(g["jpeg"]), reversed(g["raw"]))
    ]
