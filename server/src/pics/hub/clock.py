"""The hub's one clock. Every timestamp the server writes is naive UTC, which is also what SQLite's CURRENT_TIMESTAMP
gives, and goes out through the API with its offset. `Photo.captured_at` is not one of these: it is the camera's own time."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


# For response models: a stored timestamp with its offset, so the browser can show it in local time.
UtcTime = Annotated[datetime, AfterValidator(lambda at: at.replace(tzinfo=UTC))]
