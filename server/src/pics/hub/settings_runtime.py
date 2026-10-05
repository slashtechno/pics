"""Settings the owner changes without redeploying: website, Instagram, artist, trash and snapshot days.

An overlay over config.py / env: the `runtime_settings` table holds only overrides, every column
nullable, because the database is disposable — losing it reverts to the deploy-time values. No
secrets here either: alert URLs stay in the config, or a lost database would silence alerts.

docs/config.md documents the deploy-time keys; `pics gen` generates it from config.py.
"""

from dataclasses import dataclass

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Mapped, Session, mapped_column

from pics.config import HubSettings
from pics.hub.db import Base, get_db
from pics.hub.deps import get_settings
from pics.hub.share.watermark import watermark

router = APIRouter(tags=["settings"])

RUNTIME_KEYS = ("website", "instagram", "artist", "trash_days", "backups_keep")


class RuntimeSettings(Base):
    __tablename__ = "runtime_settings"

    id: Mapped[int] = mapped_column(primary_key=True, server_default=text("1"))  # one row: id 1
    website: Mapped[str | None]
    instagram: Mapped[str | None]
    artist: Mapped[str | None]
    trash_days: Mapped[int | None]
    backups_keep: Mapped[int | None]


@dataclass
class Runtime:
    """The effective value of every runtime key: the override if there is one, else the config."""

    website: str
    instagram: str
    artist: str
    trash_days: int
    backups_keep: int


def effective(db: Session, settings: HubSettings) -> Runtime:
    row = db.get(RuntimeSettings, 1)
    return Runtime(
        **{
            key: (getattr(row, key) if row is not None and getattr(row, key) is not None else getattr(settings, key))
            for key in RUNTIME_KEYS
        }
    )


class RuntimeOut(BaseModel):
    website: str
    instagram: str
    artist: str
    trash_days: int = Field(ge=0)
    backups_keep: int = Field(ge=0)


@router.get("/settings")
def show_settings(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> RuntimeOut:
    return RuntimeOut(**effective(db, settings).__dict__)


@router.put("/settings")
def change_settings(
    body: RuntimeOut, db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> RuntimeOut:
    row = db.get(RuntimeSettings, 1) or RuntimeSettings(id=1)
    for key in RUNTIME_KEYS:
        setattr(row, key, getattr(body, key))
    db.merge(row)
    db.commit()
    watermark.cache_clear()  # the mark is cached per line set: clear it so a change shows up at once
    return RuntimeOut(**effective(db, settings).__dict__)