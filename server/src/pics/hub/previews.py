"""Preview images on disk, each set stamped with the file it was made from."""

import os
import shutil
import time
from pathlib import Path
from typing import get_args

from pics.analysis.preview import Source


def _write_to_disk(path: Path, data: bytes) -> None:
    """Write and flush to disk before returning, so the stamp (written last) never outlives bytes a power cut lost."""
    with path.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


class Previews:
    """What the grid and the loupe show: `<data_dir>/previews/<photo id>/{thumb,large}.jpg`, plus a `source`
    file naming where they came from (`camera_jpeg` or `raw_embedded`). It is written last, so a crash or power cut in
    the middle of a save leaves no stamp, and the sweep in `photos/reconcile.py` builds the set again."""

    SIZES = ("thumb", "large")

    def __init__(self, data_dir: Path):
        self.root = data_dir / "previews"

    def path(self, photo_id: int, size: str) -> Path:
        assert size in self.SIZES
        return self.root / str(photo_id) / f"{size}.jpg"

    def _stamp(self, photo_id: int) -> Path:
        return self.root / str(photo_id) / "source"

    def save(self, photo_id: int, thumb: bytes, large: bytes, source: Source) -> None:
        stamp = self._stamp(photo_id)
        (self.root / str(photo_id)).mkdir(parents=True, exist_ok=True)
        before = int(self.rev(photo_id), 16)
        # No stamp while the images change: a request in that gap gets revision "0", which is never cached for
        # good, instead of the new bytes under the old revision.
        stamp.unlink(missing_ok=True)
        self._write(self.path(photo_id, "thumb"), thumb)
        self._write(self.path(photo_id, "large"), large)
        _write_to_disk(stamp, source.encode())
        if stamp.stat().st_mtime_ns <= before:  # coarse timestamps (FAT and exFAT round to 2 s): step past the old one
            later = before + 2 * 10**9
            os.utime(stamp, ns=(later, later))

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        _write_to_disk(path, data)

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

    def sweep_orphans(self, live_ids: set[int], quiet_for_s: int = 3600) -> int:
        """Remove the folders of photos that no longer exist: what a crash between a commit and `delete` leaves,
        and what a migration that deleted photos could not remove. A folder touched within `quiet_for_s` stays,
        because a photo is registered after its previews are written and before the commit shows it to others."""
        if not self.root.is_dir():
            return 0
        removed = 0
        for folder in self.root.iterdir():
            if folder.name.isdigit() and int(folder.name) not in live_ids and time.time() - folder.stat().st_mtime > quiet_for_s:
                shutil.rmtree(folder, ignore_errors=True)
                removed += 1
        return removed
