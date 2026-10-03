import secrets
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from proofs.hub.db import Base

if TYPE_CHECKING:
    from proofs.hub.photos.models import Photo


def new_share_token() -> str:
    return secrets.token_urlsafe(9)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    date: Mapped[date]
    folder: Mapped[str] = mapped_column(unique=True)  # copyparty path new uploads go to
    share_token: Mapped[str] = mapped_column(unique=True, default=new_share_token)
    is_public: Mapped[bool] = mapped_column(default=False)
    watermark: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    photos: Mapped[list["Photo"]] = relationship(
        back_populates="event", cascade="all, delete-orphan", passive_deletes=True
    )
