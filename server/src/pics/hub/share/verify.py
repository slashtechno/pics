"""`pics verify`: read the hidden ownership mark out of photo files and say which event they belong to."""

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from pics.hub import models as hub_models  # every model, so the mapper registry resolves
from pics.hub.db import make_engine
from pics.hub.share import hidden


def verify(paths: list[Path], data_dir: Path) -> None:
    """For each file: does it carry an event's hidden mark? The payloads come from the events table."""
    with Session(make_engine(data_dir)) as db:
        events = db.scalars(select(hub_models.Event)).all()
    expected = [
        (hidden.payload_for(e.id, e.folder), f"{e.name} — event {e.id}, folder {e.folder}, {e.date}") for e in events
    ]
    for path in paths:
        jpeg = path.read_bytes()
        found = hidden.match(jpeg, expected)
        if found:
            label, size, wrong = found
            print(f"{path}: YES — {label} (read at {size}, {wrong} flipped bits)")
        else:
            print(f"{path}: no readable mark (screenshot, crop, heavy edit, or an unknown event)")
