import secrets
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pics.hub.db import Base

if TYPE_CHECKING:
    from pics.hub.photos.models import Photo


def new_address() -> str:
    """A fresh random address: 128 bits, the default value of an event's one address."""
    return secrets.token_urlsafe(16)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    date: Mapped[date]
    folder: Mapped[str] = mapped_column(unique=True)  # the event's folder inside the photos volume, new uploads go here
    # The column is still named share_token: SQLite can't rename a UNIQUE column without rebuilding `events`.
    address: Mapped[str] = mapped_column("share_token", unique=True, default=new_address)
    visibility: Mapped[str] = mapped_column(default="private")  # private | link | discoverable; the access law is share/access.py
    gallery: Mapped[bool] = mapped_column(default=False)  # strangers can browse every shared photo, not just matches
    cover_photo_id: Mapped[int | None]  # the photo this event shows off; null: it picks its newest (photos/covers.py)
    aliases: Mapped[str] = mapped_column(default="")  # csv of addresses this event used to answer to; remove one to revoke it
    is_canary: Mapped[bool] = mapped_column(default=False)  # decoy; see hub/security/canary.py
    deleted: Mapped[bool] = mapped_column(default=False)  # deleted gallery: hidden, files in trash; the purge finishes it
    watermark: Mapped[bool] = mapped_column(default=True)
    watermark_website: Mapped[bool] = mapped_column(default=True)  # which identity lines the mark carries
    watermark_instagram: Mapped[bool] = mapped_column(default=True)
    hidden_mark: Mapped[bool] = mapped_column(default=False)  # invisible fingerprint in guest downloads
    reduce_downloads: Mapped[bool] = mapped_column(default=True)  # strangers get a smaller copy; off: full size
    notice: Mapped[str] = mapped_column(default="")  # shown under the gallery title; markdown subset, share/notice.py
    sort: Mapped[str] = mapped_column(default="best")  # which order a gallery opens in; photos/order.py
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    photos: Mapped[list["Photo"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )

    def alias_set(self) -> set[str]:
        """The `aliases` CSV as a set."""
        return {a for a in self.aliases.split(",") if a}
