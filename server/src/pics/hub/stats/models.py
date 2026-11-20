from datetime import date

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from pics.hub.db import Base


class Stat(Base):
    """`count` times that `kind` (with `label`) happened on `day`, for one photo (0: the event as a whole)."""

    __tablename__ = "stats"

    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    photo_id: Mapped[int] = mapped_column(
        primary_key=True, default=0
    )  # no foreign key: `forget_photos` (stats/log.py) removes a photo's counters when it goes
    day: Mapped[date] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(primary_key=True, default="")
    count: Mapped[int] = mapped_column(default=0)
