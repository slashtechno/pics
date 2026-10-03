from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from proofs.hub.db import get_db
from proofs.hub.security.log import SecurityEvent

router = APIRouter(prefix="/security", tags=["security"])


class SecurityEventOut(BaseModel):
    at: datetime
    kind: str
    ip: str
    detail: str
    alerted: bool  # met its alert rule, so a push went out (unless one of that kind just did)


@router.get("/events")
def list_events(limit: int = 200, db: Session = Depends(get_db)) -> list[SecurityEventOut]:
    rows = db.scalars(select(SecurityEvent).order_by(SecurityEvent.id.desc()).limit(min(limit, 1000)))
    return [SecurityEventOut(at=r.at, kind=r.kind, ip=r.ip, detail=r.detail, alerted=r.alerted) for r in rows]
