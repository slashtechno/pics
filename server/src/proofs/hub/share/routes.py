"""Public pages for the people in the photos: find yourself by selfie or jersey number, download.

Selfies are embedded in memory and discarded; nothing about the searcher is stored.
"""

import io
from datetime import date
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from proofs.analysis import faces as face_model
from proofs.config import HubSettings
from proofs.copyparty import Copyparty
from proofs.hub.db import get_db
from proofs.hub.deps import Previews, get_copyparty, get_previews, get_settings
from proofs.hub.photos.models import Decision, Face, FileState, Photo, PhotoNumber
from proofs.hub.ratelimit import RateLimit
from proofs.hub.share.access import photo_token, public_event, public_photo
from proofs.hub.share.render import render

router = APIRouter(prefix="/share/{share_token}", tags=["share"])

MAX_SELFIE_BYTES = 15 * 1024 * 1024
MAX_RESULTS = 100
search_limit = RateLimit(20, 60)


class EventInfo(BaseModel):
    name: str
    date: date
    photo_count: int


class SharePhoto(BaseModel):
    token: str
    score: float | None  # face similarity, when found by selfie


class SearchResult(BaseModel):
    photos: list[SharePhoto]


@router.get("")
def event_info(share_token: str, db: Session = Depends(get_db)) -> EventInfo:
    event = public_event(db, share_token)
    count = db.scalar(select(func.count()).where(Photo.event_id == event.id, Photo.decision != Decision.reject))
    return EventInfo(name=event.name, date=event.date, photo_count=count)


@router.post("/search/selfie", dependencies=[Depends(search_limit)])
async def search_selfie(
    share_token: str, selfie: UploadFile, db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> SearchResult:
    event = public_event(db, share_token)
    data = await selfie.read(MAX_SELFIE_BYTES + 1)
    if len(data) > MAX_SELFIE_BYTES:
        raise HTTPException(413, "That photo is too big. Try a smaller one.")
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except UnidentifiedImageError:
        raise HTTPException(422, "That file isn't a photo we can read.") from None
    img.thumbnail((1600, 1600))
    found = await run_in_threadpool(face_model.detect, img, settings.data_dir / "models")
    me = face_model.largest(found)
    if not me:
        raise HTTPException(422, "No face found. Try a clear, front-on photo in good light.")

    rows = db.execute(
        select(Face.photo_id, Face.embedding)
        .join(Photo)
        .where(Photo.event_id == event.id, Photo.decision != Decision.reject)
    ).all()
    if not rows:
        return SearchResult(photos=[])
    matrix = np.frombuffer(b"".join(r.embedding for r in rows), dtype=np.float32).reshape(len(rows), -1)
    scores = matrix @ me.embedding  # embeddings are L2-normalised, so this is cosine similarity
    best: dict[int, float] = {}
    for (photo_id, _), score in zip(rows, scores.tolist(), strict=True):
        if score >= face_model.MATCH_SIMILARITY:
            best[photo_id] = max(score, best.get(photo_id, -1))
    ranked = sorted(best.items(), key=lambda kv: -kv[1])[:MAX_RESULTS]
    photos = {p.id: p for p in db.scalars(select(Photo).where(Photo.id.in_(best)))}
    return SearchResult(
        photos=[SharePhoto(token=photo_token(settings.secret_key, photos[pid]), score=round(s, 3)) for pid, s in ranked]
    )


@router.get("/search/number/{number}", dependencies=[Depends(search_limit)])
def search_number(
    share_token: str, number: str, db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)
) -> SearchResult:
    event = public_event(db, share_token)
    photos = db.scalars(
        select(Photo)
        .join(PhotoNumber)
        .where(Photo.event_id == event.id, Photo.decision != Decision.reject, PhotoNumber.number == number.strip())
        .order_by(Photo.captured_at)
        .limit(MAX_RESULTS)
    ).all()
    return SearchResult(photos=[SharePhoto(token=photo_token(settings.secret_key, p), score=None) for p in photos])


@router.get("/photos/{photo_token}/{variant}", response_class=Response)
def photo_image(
    share_token: str,
    photo_token: str,
    variant: Literal["thumb", "view", "download"],
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
    previews: Previews = Depends(get_previews),
    copyparty: Copyparty = Depends(get_copyparty),
):
    event = public_event(db, share_token)
    photo = public_photo(db, settings.secret_key, event, photo_token)
    headers = {"Cache-Control": "private, max-age=3600"}
    if variant == "thumb":
        return Response(previews.path(photo.id, "thumb").read_bytes(), media_type="image/jpeg", headers=headers)
    jpeg = photo.file("jpeg")
    if variant == "download" and jpeg and jpeg.state == FileState.present:
        source = copyparty.read(jpeg.path)
    else:
        source = previews.path(photo.id, "large").read_bytes()  # RAW-only photos, and the on-screen view
    body = render(source, settings.watermark_text if event.watermark else "", settings.artist)
    if variant == "download":
        headers["Content-Disposition"] = f'attachment; filename="{photo.stem}.jpg"'
    return Response(body, media_type="image/jpeg", headers=headers)
