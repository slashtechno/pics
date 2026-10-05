import secrets
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pics.hub.db import Base

if TYPE_CHECKING:
    from pics.hub.photos.models import Photo


def new_share_token() -> str:
    return secrets.token_urlsafe(16)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    date: Mapped[date]
    folder: Mapped[str] = mapped_column(unique=True)  # copyparty path new uploads go to
    share_token: Mapped[str] = mapped_column(unique=True, default=new_share_token)
    visibility: Mapped[str] = mapped_column(default="private")  # private | link | discoverable; the access law is share/access.py
    gallery: Mapped[bool] = mapped_column(default=False)  # strangers can browse every shared photo, not just matches
    slug: Mapped[str | None] = mapped_column(unique=True)  # address for discoverable events; None: no public address
    slug_aliases: Mapped[str] = mapped_column(default="")  # comma-separated old slugs that must keep working
    is_canary: Mapped[bool] = mapped_column(default=False)  # decoy; see hub/security/canary.py
    deleted: Mapped[bool] = mapped_column(default=False)  # deleted gallery: hidden, files in trash; the purge finishes it
    watermark: Mapped[bool] = mapped_column(default=True)
    watermark_website: Mapped[bool] = mapped_column(default=True)  # which identity lines the mark carries
    watermark_instagram: Mapped[bool] = mapped_column(default=True)
    hidden_mark: Mapped[bool] = mapped_column(default=False)  # invisible fingerprint in guest downloads
    reduce_downloads: Mapped[bool] = mapped_column(default=True)  # strangers get a smaller copy; off: full size
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    photos: Mapped[list["Photo"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
