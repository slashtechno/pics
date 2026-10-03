"""Imports every model so SQLAlchemy and Alembic see the whole schema."""

from proofs.hub.events.models import Event
from proofs.hub.photos.models import Face, Photo, PhotoFile, PhotoNumber
from proofs.hub.security.log import SecurityEvent

__all__ = ["Event", "Face", "Photo", "PhotoFile", "PhotoNumber", "SecurityEvent"]
