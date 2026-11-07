"""`pics verify`: read the hidden ownership mark out of photo files and say whether it is the owner's."""

from pathlib import Path

from sqlalchemy.orm import Session

from pics.config import HubSettings
from pics.hub.db import make_engine
from pics.hub.settings.effective import effective
from pics.hub.share import hidden


def verify(paths: list[Path], settings: HubSettings) -> None:
    """For each file: does it carry the owner's mark, the current Artist name?"""
    with Session(make_engine(settings.data_dir)) as db:
        artist = effective(db, settings).artist
    try:
        expected = [(hidden.payload_for(artist), artist)]
    except hidden.MarkError as e:
        raise SystemExit(str(e)) from None
    for path in paths:
        found = hidden.match(path.read_bytes(), expected)
        if found:
            label, size, wrong = found
            print(f"{path}: YES — marked as {label} (read at {size}, {wrong} flipped bits)")
        else:
            print(
                f"{path}: no readable mark of {artist} (screenshot, crop, heavy edit, or marked under another Artist name)"
            )
