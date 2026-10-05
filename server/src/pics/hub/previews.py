"""Preview images on disk."""

import shutil
from pathlib import Path


class Previews:
    """Previews made by the importer: `<data_dir>/previews/<photo id>/{thumb,large}.jpg`."""

    SIZES = ("thumb", "large")

    def __init__(self, data_dir: Path):
        self.root = data_dir / "previews"

    def path(self, photo_id: int, size: str) -> Path:
        assert size in self.SIZES
        return self.root / str(photo_id) / f"{size}.jpg"

    def save(self, photo_id: int, thumb: bytes, large: bytes) -> None:
        (self.root / str(photo_id)).mkdir(parents=True, exist_ok=True)
        self.path(photo_id, "thumb").write_bytes(thumb)
        self.path(photo_id, "large").write_bytes(large)

    def delete(self, photo_ids: list[int]) -> None:
        for pid in photo_ids:
            shutil.rmtree(self.root / str(pid), ignore_errors=True)
