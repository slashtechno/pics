"""Imports every model so SQLAlchemy and Alembic see the whole schema."""

from pics.hub.events.models import Event
from pics.hub.photos.models import Face, Photo, PhotoFile, PhotoNumber
from pics.hub.security.log import SecurityEvent

__all__ = ["Event", "Face", "Photo", "PhotoFile", "PhotoNumber", "SecurityEvent"]
