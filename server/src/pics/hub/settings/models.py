"""The one-row table of runtime-setting overrides."""

from sqlalchemy import JSON, text
from sqlalchemy.orm import Mapped, mapped_column

from pics.hub.db import Base


class RuntimeSettings(Base):
    __tablename__ = "runtime_settings"

    id: Mapped[int] = mapped_column(primary_key=True, server_default=text("1"))  # one row: id 1
    links: Mapped[list | None] = mapped_column(JSON)  # the owner's profile links, as ProfileLink dicts
    artist: Mapped[str | None]
    trash_days: Mapped[int | None]
    backups_keep: Mapped[int | None]
