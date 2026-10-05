"""Public pages for the people in the photos: find yourself by selfie or jersey number, download.

Every route takes its event from `shared_event`, which runs the access check in access.py.
Selfies are embedded in memory and discarded; only the search's IP and result count are logged.
"""

import io
import warnings
from datetime import date
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from pics.analysis import faces as face_model
from pics.analysis.preview import open_embedded, open_jpeg
from pics.config import HubSettings
from pics.copyparty import Copyparty
from pics.hub.db import get_db
from pics.hub.deps import Previews, get_copyparty, get_previews, get_security_log, get_settings
from pics.hub.events.models import Event
from pics.hub.photos.covers import cover_photo
from pics.hub.photos.models import Face, FileState, Photo, PhotoNumber
from pics.hub.photos.order import CAPTURE_ORDER, arrange
from pics.hub.ratelimit import RateLimit, client_ip
from pics.hub.security.log import SecurityLog
from pics.hub.settings_runtime import effective
from pics.hub.share import hidden, identity
from pics.hub.share.access import photo_token, public_event, public_photo, visible
from pics.hub.share.hidden import hidden_payload_for
from pics.hub.share.notice import notice_html
from pics.hub.share.render import REDUCED_EDGE, render
from pics.hub.share.watermark import watermark

router = APIRouter(prefix="/share/{address}", tags=["share"])

MAX_SELFIE_BYTES = 15 * 1024 * 1024
MAX_SELFIE_PIXELS = 50_000_000  # anything bigger is a decompression bomb, not a phone photo
MAX_RESULTS = 100

# What a guest costs, and the room a bucket has to leave for a whole wifi sharing one public IP. Reads
# get room to arrive in a burst — a gallery is a screenful of thumbnails, not a drip. The numbers
# follow the work: a thumbnail is a file off disk, a view re-encodes, a download renders, watermarks,
# marks and logs, and a selfie search runs a face model.
IMAGE_LIMITS = {
    "thumb": RateLimit(240, 240, "thumbnail requests"),
    "view": RateLimit(60, 120, "photo requests"),
    "download": RateLimit(30, 30, "downloads"),
}
gallery_limit = RateLimit(60, 60, "gallery listings")  # one per page load, and cheap
selfie_limit = RateLimit(20, 20, "selfie searches")  # a face model per call: the one real cost
number_limit = RateLimit(60, 60, "number searches")


class EventInfo(BaseModel):
    name: str
    date: date
    photo_count: int
    gallery: bool  # strangers may browse every shared photo
    has_numbers: bool  # offer the number search only when some shared photo has one
    notice: str  # the owner's line under the title, already rendered and sanitized (share/notice.py)


class SharePhoto(BaseModel):
    token: str
    score: float | None  # face similarity, when found by selfie


class SearchResult(BaseModel):
    photos: list[SharePhoto]


def shared_event(
    address: str, request: Request, db: Session = Depends(get_db), security: SecurityLog = Depends(get_security_log)
) -> Event:
    return public_event(db, security, client_ip(request), address)


def _result(photos: list[Photo], secret: str, scores: dict[int, float] | None = None) -> SearchResult:
    return SearchResult(
        photos=[
            SharePhoto(token=photo_token(secret, p), score=round(scores[p.id], 3) if scores else None) for p in photos
        ]
    )


@router.get("")
def event_info(event: Event = Depends(shared_event), db: Session = Depends(get_db)) -> EventInfo:
    count = db.scalar(select(func.count()).select_from(Photo).where(Photo.event_id == event.id, visible()))
    numbers = db.scalar(
        select(func.count()).select_from(PhotoNumber).join(Photo).where(Photo.event_id == event.id, visible())
    )
    return EventInfo(
        name=event.name,
        date=event.date,
        photo_count=count,
        gallery=event.gallery,
        has_numbers=numbers > 0,
        notice=notice_html(event.notice),
    )


@router.get("/gallery", dependencies=[Depends(gallery_limit)])
def gallery(
    event: Event = Depends(shared_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
) -> SearchResult:
    """Every shared photo, for events the owner opened up; for people whose face isn't in their photos.

    The order is the event's own setting, in photos/order.py: the owner decides, and a guest neither
    sees the stars behind it nor gets a way to ask for a different order.

    Flat, not grouped into bursts: a guest's gallery shows every shared photo as its own tile, so each
    one sorts on its own rating."""
    if not event.gallery:
        raise HTTPException(404, "This event has no gallery. Search by selfie instead.")
    photos = db.scalars(select(Photo).where(Photo.event_id == event.id, visible()).order_by(*CAPTURE_ORDER))
    return _result(arrange(list(photos), event.sort), settings.secret_key)


def _open_selfie(data: bytes) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data))
            if img.width * img.height > MAX_SELFIE_PIXELS:
                raise HTTPException(413, "That photo is too big. Try a smaller one.")
            return ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError):
        raise HTTPException(422, "That file isn't a photo we can read.") from None


@router.post("/search/selfie", dependencies=[Depends(selfie_limit)])
async def search_selfie(
    selfie: UploadFile,
    request: Request,
    event: Event = Depends(shared_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
    security: SecurityLog = Depends(get_security_log),
) -> SearchResult:
    data = await selfie.read(MAX_SELFIE_BYTES + 1)
    if len(data) > MAX_SELFIE_BYTES:
        raise HTTPException(413, "That photo is too big. Try a smaller one.")
    img = _open_selfie(data)
    img.thumbnail((1600, 1600))
    me = face_model.largest(await run_in_threadpool(face_model.detect, img, settings.data_dir / "models"))
    if not me:
        raise HTTPException(422, "No face found. Try a clear, front-on photo in good light.")

    rows = db.execute(
        select(Face.photo_id, Face.embedding).join(Photo).where(Photo.event_id == event.id, visible())
    ).all()
    best: dict[int, float] = {}
    if rows:
        matrix = np.frombuffer(b"".join(r.embedding for r in rows), dtype=np.float32).reshape(len(rows), -1)
        scores = matrix @ me.embedding  # embeddings are L2-normalised, so this is cosine similarity
        for (photo_id, _), score in zip(rows, scores.tolist(), strict=True):
            if score >= face_model.MATCH_SIMILARITY:
                best[photo_id] = max(score, best.get(photo_id, -1))
    ranked = sorted(best, key=lambda pid: -best[pid])[:MAX_RESULTS]
    photos = {p.id: p for p in db.scalars(select(Photo).where(Photo.id.in_(ranked)))}
    security.record("selfie_search", client_ip(request), f"event {event.id}: {len(ranked)} matches")
    return _result([photos[pid] for pid in ranked], settings.secret_key, best)


@router.get("/search/number/{number}", dependencies=[Depends(number_limit)])
def search_number(
    number: str,
    request: Request,
    event: Event = Depends(shared_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
    security: SecurityLog = Depends(get_security_log),
) -> SearchResult:
    photos = db.scalars(
        select(Photo)
        .join(PhotoNumber)
        .where(Photo.event_id == event.id, visible(), PhotoNumber.number == number.strip())
        .order_by(Photo.captured_at)
        .limit(MAX_RESULTS)
    ).all()
    security.record(
        "number_search", client_ip(request), f"event {event.id}: #{number.strip()[:5]}, {len(photos)} matches"
    )
    return _result(list(photos), settings.secret_key)


def _share_source(photo: Photo, variant: str, copyparty: Copyparty, previews: Previews, reduced: bool) -> Image.Image:
    """Best source for what a stranger gets: the camera JPEG, else the JPEG embedded in the RAW
    (photos kept as RAW only), else the stored preview. The on-screen view always uses the preview."""
    jpeg, raw = photo.file("jpeg"), photo.file("raw")
    edge = REDUCED_EDGE if reduced else None
    if variant == "download" and jpeg and jpeg.state == FileState.present:
        return open_jpeg(copyparty.read(jpeg.path), edge)
    if variant == "download" and raw and raw.state == FileState.present:
        return open_embedded(copyparty.read(raw.path), edge)
    return open_jpeg(previews.path(photo.id, "large").read_bytes(), REDUCED_EDGE)


@router.get("/photos/{photo_token}/{variant}", response_class=Response)
def photo_image(
    photo_token: str,
    variant: Literal["thumb", "view", "download"],
    request: Request,
    event: Event = Depends(shared_event),
    db: Session = Depends(get_db),
    settings: HubSettings = Depends(get_settings),
    previews: Previews = Depends(get_previews),
    copyparty: Copyparty = Depends(get_copyparty),
    security: SecurityLog = Depends(get_security_log),
):
    IMAGE_LIMITS[variant](request)  # before the work: the limit is there to protect the render
    ip = client_ip(request)
    photo = public_photo(db, security, ip, settings.secret_key, event, photo_token)
    headers = {"Cache-Control": "private, max-age=3600"}
    if variant == "thumb":
        return Response(previews.path(photo.id, "thumb").read_bytes(), media_type="image/jpeg", headers=headers)
    reduced = variant != "download" or event.reduce_downloads
    runtime = effective(db, settings)
    lines = identity.watermark_lines(runtime, event.watermark_website, event.watermark_instagram)
    mark = watermark(tuple(lines)) if event.watermark else None
    body = render(_share_source(photo, variant, copyparty, previews, reduced), mark, runtime.artist, reduced)
    if variant == "download":
        if event.hidden_mark:
            body = hidden.embed(body, hidden_payload_for(event))
        security.record("download", ip, f"event {event.id}, photo {photo.id}")
        headers["Content-Disposition"] = f'attachment; filename="{photo.stem}.jpg"'
    return Response(body, media_type="image/jpeg", headers=headers)


class DiscoverableEvent(BaseModel):
    """One row of the public portfolio at /: the guest pages load it without a token."""

    address: str
    name: str
    date: date
    photos: int
    cover: str | None  # signed photo token of the event's cover (hub/photos/covers.py), or none


discoverable_router = APIRouter(prefix="/discoverable", tags=["share"])


class ProfileOut(BaseModel):
    """The owner's public identity, for the home page links. Nothing secret, and shown to guests only."""

    website: dict[str, str] | None
    instagram: dict[str, str] | None


profile_router = APIRouter(prefix="/profile", tags=["share"])


@profile_router.get("")
def public_profile(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> ProfileOut:
    return ProfileOut(**identity.profile(effective(db, settings)))


@discoverable_router.get("")
def discoverable_events(db: Session = Depends(get_db), settings: HubSettings = Depends(get_settings)) -> list[DiscoverableEvent]:
    """Events the owner set to discoverable, newest first. Only shared photos count — so an event with
    nothing shared is not listed at all: a stranger would land on an empty event. It appears as soon as
    one photo is shared."""
    rows = db.execute(
        select(Event, func.count(Photo.id))
        .outerjoin(Photo, and_(Photo.event_id == Event.id, visible()))
        .where(Event.visibility == "discoverable", Event.deleted.is_(False), Event.is_canary.is_(False))
        .group_by(Event.id)
        .order_by(Event.date.desc(), Event.id.desc())
    ).all()
    secret = settings.secret_key
    out = []
    for event, count in rows:
        if not count:
            continue  # discoverable with nothing shared yet: nothing to show, so nothing to offer
        cover = cover_photo(db, event)
        out.append(
            DiscoverableEvent(
                address=event.address, name=event.name, date=event.date, photos=count,
                cover=photo_token(secret, cover) if cover else None,
            )
        )
    return out
