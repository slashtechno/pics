from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from pics.hub.clock import UtcTime
from pics.hub.deps import get_db
from pics.hub.security.log import SecurityEvent

router = APIRouter(prefix="/security", tags=["security"])


class SecurityEventOut(BaseModel):
    at: UtcTime
    kind: str
    ip: str
    detail: str
    alerted: bool  # met its alert rule, so a push went out (unless one of that kind just did)


@router.get("/events")
def list_events(limit: int = Query(200, ge=1, le=1000), db: Session = Depends(get_db)) -> list[SecurityEventOut]:
    rows = db.scalars(select(SecurityEvent).order_by(SecurityEvent.id.desc()).limit(limit))
    return [SecurityEventOut(at=r.at, kind=r.kind, ip=r.ip, detail=r.detail, alerted=r.alerted) for r in rows]
