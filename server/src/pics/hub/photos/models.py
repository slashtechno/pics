from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

import numpy as np
from sqlalchemy import BigInteger, ForeignKey, LargeBinary, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pics.hub.db import Base

if TYPE_CHECKING:
    from pics.hub.events.models import Event


class Decision(StrEnum):
    """Which of a photo's files to keep. Applying a decision moves the others to the trash."""

    undecided = "undecided"  # nothing happens to its files
    keep_both = "keep_both"
    keep_jpeg = "keep_jpeg"  # fine as shot: the RAW goes
    keep_raw = "keep_raw"  # the JPEG is no good but the RAW has something: the JPEG goes
    reject = "reject"  # both go


class FileState(StrEnum):
    pending = "pending"  # importer registered it; upload not finished
    present = "present"  # at `path` on the NAS
    trashed = "trashed"  # at `trash_path` in the trash volume; restorable until purged
    deleted = "deleted"  # purged from the trash. The row stays while its photo has another file; when the last one is purged the photo goes and `PurgedFile` keeps the hashes.


UNRATED_STARS = 3  # what a photo nobody rated counts as when ordering and filtering (web/src/lib/stars.ts says the same)


class Photo(Base):
    __tablename__ = "photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    stem: Mapped[str]
    captured_at: Mapped[datetime | None]
    camera: Mapped[str]
    serial: Mapped[str]
    camera_rating: Mapped[int]  # stars set on the camera, never changed here
    rating: Mapped[int]  # stars set while culling; starts at camera_rating
    decision: Mapped[Decision] = mapped_column(default=Decision.undecided)
    shared: Mapped[bool] = mapped_column(default=False)  # strangers can find it; only ever set by the owner
    exposure: Mapped[str]
    mean_luma: Mapped[float]
    sharpness: Mapped[float]
    dhash: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    event: Mapped["Event"] = relationship(back_populates="photos")
    files: Mapped[list["PhotoFile"]] = relationship(
        back_populates="photo", cascade="all, delete-orphan", passive_deletes=True
    )
    faces: Mapped[list["Face"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    numbers: Mapped[list["PhotoNumber"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)

    @property
    def stars(self) -> int:
        """The rating to order and filter by: an unrated photo counts as UNRATED_STARS, so the ones you
        passed over sit in the middle instead of below everything. What the screen shows stays `rating`."""
        return self.rating or UNRATED_STARS

    def file(self, kind: str) -> "PhotoFile | None":
        """The photo's JPEG or RAW, unless it never existed or was purged from the trash."""
        return next((f for f in self.files if f.kind == kind and f.state != FileState.deleted), None)


class PhotoFile(Base):
    __tablename__ = "photo_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str]  # "jpeg" | "raw"
    name: Mapped[str]  # filename as imported
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(unique=True)  # the duplicate check: one file, one row (a purged photo's hashes are in `PurgedFile`)
    state: Mapped[FileState] = mapped_column(default=FileState.pending)
    path: Mapped[str | None]  # copyparty path while present
    trash_path: Mapped[str | None]  # copyparty path while trashed
    trashed_at: Mapped[datetime | None]  # starts the purge countdown; UTC, see hub/clock.py

    photo: Mapped[Photo] = relationship(back_populates="files")


class PurgedFile(Base):
    """All that is kept of a photo once every one of its files is purged: the hashes, so importing the same
    files again skips them unless the importer is told to bring them back. See docs/storage.md."""

    __tablename__ = "purged_files"

    sha256: Mapped[str] = mapped_column(primary_key=True)


class Face(Base):
    __tablename__ = "faces"

    id: Mapped[int] = mapped_column(primary_key=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)
    x: Mapped[float]
    y: Mapped[float]
    w: Mapped[float]
    h: Mapped[float]
    score: Mapped[float]
    embedding: Mapped[bytes] = mapped_column(LargeBinary)  # float32[512]

    def vector(self) -> np.ndarray:
        return np.frombuffer(self.embedding, dtype=np.float32)


class PhotoNumber(Base):
    __tablename__ = "photo_numbers"

    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), primary_key=True)
    number: Mapped[str] = mapped_column(primary_key=True, index=True)
