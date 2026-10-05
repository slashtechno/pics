"""Imports every model so SQLAlchemy sees the whole schema (the SQL itself comes from the dbmate migrations)."""

from pics.hub.events.models import Event
from pics.hub.photos.models import Face, Photo, PhotoFile, PhotoNumber
from pics.hub.security.log import SecurityEvent
from pics.hub.settings_runtime import RuntimeSettings

__all__ = ["Event", "Face", "Photo", "PhotoFile", "PhotoNumber", "RuntimeSettings", "SecurityEvent"]
