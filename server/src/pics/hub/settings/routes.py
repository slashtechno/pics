"""Settings the owner changes without redeploying: profile links, artist, trash and snapshot days.

An overlay over config.py / env: the `runtime_settings` table holds only overrides, every column
nullable, because the database is disposable — losing it reverts to the deploy-time values. No
secrets here either: alert URLs stay in the config, or a lost database would silence alerts.

docs/config.md documents the deploy-time keys; `pics gen` generates it from config.py.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.deps import get_db, get_settings
from pics.hub.events.models import Event
from pics.hub.settings.effective import RUNTIME_KEYS, RuntimeOut, effective
from pics.hub.settings.models import RuntimeSettings
from pics.hub.share import hidden
from pics.hub.share.watermark import watermark

router = APIRouter(tags=["settings"])


@router.get("/settings")
def show_settings(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> RuntimeOut:
    return effective(db, settings)


@router.put("/settings")
def change_settings(
    body: RuntimeOut, db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> RuntimeOut:
    if db.scalar(select(Event.id).where(Event.hidden_mark).limit(1)):
        hidden.payload_for(body.artist)  # an event marks its downloads with this name: it must still fit
    row = db.get(RuntimeSettings, 1) or RuntimeSettings(id=1)
    values = body.model_dump()
    for key in RUNTIME_KEYS:
        setattr(row, key, values[key])
    db.merge(row)
    db.commit()
    watermark.cache_clear()  # the mark is cached per line set: clear it so a change shows up at once
    return effective(db, settings)


@router.delete("/settings")
def reset_settings(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> RuntimeOut:
    """Hand every setting back to the deploy-time config: the overrides are the row, so deleting it is the reset."""
    row = db.get(RuntimeSettings, 1)
    if row:
        db.delete(row)
        db.commit()
    watermark.cache_clear()
    return effective(db, settings)
