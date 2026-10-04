"""A decoy share link that exists only in the database and is never shown or handed out.

If anyone ever opens it, they got it by reading the database or a backup of it: that's the alert.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from pics.hub.events.models import Event


def ensure_canary(db: Session, root: str) -> None:
    if db.scalar(select(Event).where(Event.is_canary)):
        return
    # Looks like an ordinary, live event so a reader of a leaked database would want to try it
    db.add(
        Event(
            name="Spring formal",
            date=date(2026, 4, 18),
            folder=f"{root}/.canary",
            visibility="link",
            is_canary=True,
        )
    )
    db.commit()
