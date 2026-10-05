"""Dependencies for routes that act on one photo."""

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from pics.hub.deps import get_db
from pics.hub.photos.models import Photo


def get_photo(photo_id: int, db: Session = Depends(get_db)) -> Photo:
    photo = db.get(Photo, photo_id)
    if not photo:
        raise HTTPException(404, "No such photo")
    return photo


def require_live(photo: Photo) -> Photo:
    """Photos of a deleted or canary event are read-only; every write and export goes through here."""
    if photo.event.deleted or photo.event.is_canary:
        raise HTTPException(404, "No such photo")
    return photo


def get_live_photo(photo: Photo = Depends(get_photo)) -> Photo:
    return require_live(photo)
