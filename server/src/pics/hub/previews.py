"""Preview images on disk, each set stamped with the file it was made from."""

import shutil
from pathlib import Path
from typing import get_args

from pics.analysis.preview import Source


class Previews:
    """What the grid and the loupe show: `<data_dir>/previews/<photo id>/{thumb,large}.jpg`, plus a `source`
    file naming where they came from (`camera_jpeg` or `raw_embedded`). It is written last, so a crash in
    the middle of a save leaves the old stamp, and the sweep in `photos/reconcile.py` builds the set again."""

    SIZES = ("thumb", "large")

    def __init__(self, data_dir: Path):
        self.root = data_dir / "previews"

    def path(self, photo_id: int, size: str) -> Path:
        assert size in self.SIZES
        return self.root / str(photo_id) / f"{size}.jpg"

    def _stamp(self, photo_id: int) -> Path:
        return self.root / str(photo_id) / "source"

    def save(self, photo_id: int, thumb: bytes, large: bytes, source: Source) -> None:
        (self.root / str(photo_id)).mkdir(parents=True, exist_ok=True)
        self.path(photo_id, "thumb").write_bytes(thumb)
        self.path(photo_id, "large").write_bytes(large)
        self._stamp(photo_id).write_text(source)

    def stamp(self, photo_id: int) -> tuple[Source | None, str]:
        """(what the previews were made from, a token that changes whenever they are made again). The source is
        None if they are missing or from before the stamp; a URL carrying the token can be cached for good."""
        try:
            path = self._stamp(photo_id)
            text, rev = path.read_text(), format(path.stat().st_mtime_ns, "x")
        except FileNotFoundError:
            return None, "0"
        return (text if text in get_args(Source) else None), rev

    def source(self, photo_id: int) -> Source | None:
        return self.stamp(photo_id)[0]

    def rev(self, photo_id: int) -> str:
        return self.stamp(photo_id)[1]

    def delete(self, photo_ids: list[int]) -> None:
        for pid in photo_ids:
            shutil.rmtree(self.root / str(pid), ignore_errors=True)
