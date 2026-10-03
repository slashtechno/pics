"""Security events: every one is stored (the Security page), some also push an alert via Apprise.

Alert rules live in RULES below. Apprise URLs come from HUB_ALERT_URLS; see docs/security.md.
"""

import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from proofs.hub.db import Base

log = logging.getLogger(__name__)
RETENTION_DAYS = 180
ALERT_COOLDOWN_S = 30 * 60  # at most one push per kind per half hour, so an attack can't flood your phone


class SecurityEvent(Base):
    __tablename__ = "security_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
    kind: Mapped[str] = mapped_column(index=True)
    ip: Mapped[str]
    detail: Mapped[str]
    alerted: Mapped[bool] = mapped_column(default=False)  # this event met its alert rule


@dataclass
class Rule:
    title: str
    threshold: int = 1  # alert once this many of the kind happen within `window`
    window: timedelta = timedelta(hours=1)
    per_ip: bool = False  # count per client IP instead of overall


RULES: dict[str, Rule] = {
    "canary_link": Rule("Canary link opened: your database or a backup of it has leaked"),
    "login_new_ip": Rule("Owner login from a new IP address"),
    "login_failed": Rule("Repeated failed owner logins", threshold=5, window=timedelta(minutes=15)),
    "bad_token": Rule("Someone is guessing share or photo links", threshold=30),
    "download": Rule("One visitor downloaded a lot of photos", threshold=100, per_ip=True),
}
# Recorded without alerting: login_ok, owner_blocked, selfie_search, number_search


class SecurityLog:
    def __init__(self, sessions: sessionmaker, alert_urls: list[str]):
        self._sessions = sessions
        self._notifier = None
        if alert_urls:
            import apprise

            self._notifier = apprise.Apprise()
            for url in alert_urls:
                if not self._notifier.add(url):
                    raise ValueError(f"HUB_ALERT_URLS: Apprise doesn't understand {url.split(':', 1)[0]}://...")
        self._last_alert: dict[str, float] = {}
        self._lock = threading.Lock()

    def record(self, kind: str, ip: str, detail: str = "") -> None:
        with self._sessions() as db:
            event = SecurityEvent(kind=kind, ip=ip, detail=detail[:500])
            db.add(event)
            db.commit()
            rule = RULES.get(kind)
            if rule and self._count(db, kind, ip, rule) >= rule.threshold:
                event.alerted = True
                db.commit()
                self._alert(kind, f"{rule.title}\nIP: {ip}\n{detail}".strip())

    def seen_ip(self, db: Session, kind: str, ip: str) -> bool:
        return db.scalar(select(func.count()).where(SecurityEvent.kind == kind, SecurityEvent.ip == ip)) > 0

    def prune(self) -> None:
        with self._sessions() as db:
            db.execute(delete(SecurityEvent).where(SecurityEvent.at < datetime.now() - timedelta(days=RETENTION_DAYS)))
            db.commit()

    def _count(self, db: Session, kind: str, ip: str, rule: Rule) -> int:
        query = select(func.count()).where(SecurityEvent.kind == kind, SecurityEvent.at >= datetime.now() - rule.window)
        if rule.per_ip:
            query = query.where(SecurityEvent.ip == ip)
        return db.scalar(query)

    def _alert(self, kind: str, body: str) -> None:
        with self._lock:
            if time.monotonic() - self._last_alert.get(kind, -ALERT_COOLDOWN_S) < ALERT_COOLDOWN_S:
                return
            self._last_alert[kind] = time.monotonic()
        log.warning("security alert: %s", body)
        if self._notifier:
            # In the background: a slow webhook must not slow down, or fail, the request that triggered it
            threading.Thread(
                target=self._notifier.notify, kwargs={"title": "proofs security", "body": body}, daemon=True
            ).start()
