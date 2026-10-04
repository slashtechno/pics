"""Imports every model so SQLAlchemy and Alembic see the whole schema."""

from pics.hub.events.models import Event
from pics.hub.photos.models import Face, Photo, PhotoFile, PhotoNumber
from pics.hub.security.log import SecurityEvent
from pics.hub.settings_runtime import RuntimeSettings

__all__ = ["Event", "Face", "Photo", "PhotoFile", "PhotoNumber", "RuntimeSettings", "SecurityEvent"]
