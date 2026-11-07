"""The effective runtime settings: the override if there is one, else the deploy-time config."""

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from pics.config import MAX_LINKS, HubSettings, ProfileLink
from pics.hub.settings.models import RuntimeSettings

RUNTIME_KEYS = ("links", "artist", "trash_days", "backups_keep")


class RuntimeOut(BaseModel):
    links: list[ProfileLink] = Field(max_length=MAX_LINKS)
    artist: str
    trash_days: int = Field(ge=0)
    backups_keep: int = Field(ge=0)


def effective(db: Session, settings: HubSettings) -> RuntimeOut:
    row = db.get(RuntimeSettings, 1)
    return RuntimeOut(
        **{
            key: (getattr(row, key) if row is not None and getattr(row, key) is not None else getattr(settings, key))
            for key in RUNTIME_KEYS
        }
    )
