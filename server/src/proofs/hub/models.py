"""Imports every model so SQLAlchemy and Alembic see the whole schema."""

from proofs.hub.events.models import Event
from proofs.hub.photos.models import Face, Photo, PhotoFile, PhotoNumber

__all__ = ["Event", "Face", "Photo", "PhotoFile", "PhotoNumber"]
