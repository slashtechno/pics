"""FastAPI dependencies shared by hub features. Everything lives on app.state, set in app.py."""

import shutil
from pathlib import Path

from fastapi import Request

from proofs.config import HubSettings
from proofs.copyparty import Copyparty
from proofs.hub.security.log import SecurityLog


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


def get_settings(request: Request) -> HubSettings:
    return request.app.state.settings


def get_copyparty(request: Request) -> Copyparty:
    return request.app.state.copyparty


def get_previews(request: Request) -> Previews:
    return request.app.state.previews


def get_security_log(request: Request) -> SecurityLog:
    return request.app.state.security
