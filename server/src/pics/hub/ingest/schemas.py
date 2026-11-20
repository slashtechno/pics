"""What the importer sends the hub. Both sides import these models, so the contract can't drift."""

import base64
from datetime import datetime
from typing import Annotated, Literal

import numpy as np
from pydantic import AfterValidator, BaseModel, field_validator

from pics.analysis.preview import Source

EMBEDDING_BYTES = 512 * 4  # float32[512]


def _relative(path: str) -> str:
    """The database holds paths relative to a volume. An importer that still sends full ones would write them back."""
    if path.startswith("/") or ".." in path.split("/"):
        raise ValueError(
            "send the path relative to the photos volume (2026-10-03 Game/DSC_0001.JPG); update the importer"
        )
    return path


RelativePath = Annotated[str, AfterValidator(_relative)]


class FileIn(BaseModel):
    kind: Literal["jpeg", "raw"]
    name: str
    size: int
    sha256: str
    path: RelativePath | None = None  # set when the file is already on the NAS (indexed in place)


class FaceIn(BaseModel):
    box: tuple[float, float, float, float]
    score: float
    embedding_b64: str  # float32[512], base64: exact and a third the size of a JSON float list

    @field_validator("embedding_b64")
    @classmethod
    def _is_512_float32s(cls, value: str) -> str:
        try:
            raw = base64.b64decode(value, validate=True)
        except ValueError:
            raise ValueError("embedding_b64 is not base64") from None
        if len(raw) != EMBEDDING_BYTES:
            raise ValueError(f"embedding_b64 must decode to {EMBEDDING_BYTES} bytes (float32[512]), got {len(raw)}")
        return value

    @classmethod
    def encode(cls, box, score: float, embedding: np.ndarray) -> "FaceIn":
        return cls(
            box=box, score=score, embedding_b64=base64.b64encode(embedding.astype(np.float32).tobytes()).decode()
        )

    def embedding(self) -> bytes:
        return base64.b64decode(self.embedding_b64)


class Analysis(BaseModel):
    """What the importer measures from a photo's picture. `pics reanalyze` replaces exactly this."""

    preview_source: Source  # the file the previews sent with it were made from
    exposure: str
    mean_luma: float
    sharpness: float
    dhash: int
    faces: list[FaceIn]
    numbers: list[str]


class PhotoIn(Analysis):
    event_id: int
    stem: str
    captured_at: datetime | None
    camera: str
    serial: str
    camera_rating: int
    files: list[FileIn]
    reimport: bool = False  # bring back files whose earlier copies were purged from the trash; live duplicates still refuse


class RegisteredFile(BaseModel):
    id: int
    sha256: str
    decision_reset: bool = False  # bringing this file back undid the photo's "keep only the other kind", so it is undecided again


class Registered(BaseModel):
    photo_id: int
    files: list[RegisteredFile]


class PresentFile(BaseModel):
    kind: Literal["jpeg", "raw"]
    path: str


class PresentPhoto(BaseModel):
    """A photo with the files that are on the NAS now, for `pics reanalyze` to fetch."""

    photo_id: int
    stem: str
    files: list[PresentFile]


class KnownIn(BaseModel):
    sha256: list[str]


class KnownFile(BaseModel):
    sha256: str
    file_id: int | None  # None: purged together with its whole photo, so only the hash is left
    photo_id: int | None  # the photo it belongs to: a file a pair gained later joins it instead of re-registering
    uploaded: bool  # False: registered, but the upload never finished; the importer resumes it
    purged: bool  # deleted from the trash (on purpose, or by the grace running out): skipped unless the import says to bring it back


class UploadedIn(BaseModel):
    path: RelativePath
