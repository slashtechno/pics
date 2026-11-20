"""Plain helpers the hub tests share: put photos into an event, onto the NAS, and read them back."""

import io
import json

from PIL import Image
from sqlalchemy import update
from sqlalchemy.orm import Session

from pics.analysis.preview import choose_source
from pics.hub.db import make_engine
from pics.hub.events.models import Event
from pics.hub.ingest.schemas import FileIn, PhotoIn
from pics.hub.photos.models import FileState, PhotoFile
from pics.storage import join

GREY = (90, 90, 90)


def jpeg_bytes(color=GREY) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(buf, "JPEG")
    return buf.getvalue()


def ingest(hub, event_id, stem="DSC_1", sha="a", kinds=("jpeg", "raw"), numbers=(), faces=(), preview=GREY, sha256s=None, source=None, reimport=False):
    """Post one photo to the hub as the importer would and return the response. `faces` are raw dicts, so a
    test can send a malformed one. Each file's sha256 is `{sha}-{kind}`, unless `sha256s` gives one per kind."""
    photo = PhotoIn(
        event_id=event_id,
        stem=stem,
        preview_source=source or choose_source("jpeg" in kinds, "raw" in kinds),
        captured_at=None,
        camera="C",
        serial="1",
        camera_rating=2,
        exposure="ok",
        mean_luma=100,
        sharpness=1,
        dhash=0,
        faces=[],
        reimport=reimport,
        numbers=list(numbers),
        files=[FileIn(kind=k, name=f"{stem}.{k}", size=1, sha256=(sha256s or {}).get(k, f"{sha}-{k}")) for k in kinds],
    ).model_dump(mode="json")
    photo["faces"] = list(faces)
    return hub.post(
        "/api/ingest/photos",
        data={"meta": json.dumps(photo)},
        files={"thumb": ("t.jpg", jpeg_bytes(preview)), "large": ("l.jpg", jpeg_bytes(preview))},
    )


def register(hub, event_id, stem="DSC_1", sha="a", decision=None, shared=False, **kwargs) -> int:
    """Ingest a photo, optionally decide and share it, and return its id. The files are registered but
    not uploaded: `store` puts them on the NAS."""
    r = ingest(hub, event_id, stem=stem, sha=sha, **kwargs)
    assert r.status_code == 200, r.text
    pid = r.json()["photo_id"]
    if decision or shared:
        assert hub.patch(f"/api/photos/{pid}", json={"decision": decision, "shared": shared}).status_code == 204
    return pid


def files_of(hub, event_id, photo_id=None) -> list[dict]:
    """The file rows of an event's photos (of one photo, if `photo_id` is given), as the owner sees them."""
    photos = hub.get(f"/api/events/{event_id}/photos").json()
    return [f for p in photos if photo_id in (None, p["id"]) for f in p["files"]]


def store(hub, storage, tmp_path, event, pid, color=GREY, jpeg=None) -> dict[str, str]:
    """Put each of the photo's files on the NAS and report it uploaded, like the importer does. Returns
    the NAS path of each kind."""
    paths = {}
    for f in files_of(hub, event["id"], pid):
        local = tmp_path / f["name"]
        local.write_bytes(jpeg or jpeg_bytes(color))
        paths[f["kind"]] = storage.relative(storage.upload(local, join(storage.at(event["folder"]), f["name"])).path)
        assert hub.post(f"/api/ingest/files/{f['id']}/uploaded", json={"path": paths[f["kind"]]}).status_code == 204
    return paths


def thumb_color(anon, address, token):
    """What the guest's thumbnail shows, so a test can say *which* photo a signed token is."""
    r = anon.get(f"/api/share/{address}/photos/{token}/thumb")
    assert r.status_code == 200, r.text
    return Image.open(io.BytesIO(r.content)).convert("RGB").getpixel((0, 0))


def db_of(hub_settings) -> Session:
    """A session on the hub's database, for the few things a test must set that no route can."""
    return Session(bind=make_engine(hub_settings.data_dir))


def flag_event(hub_settings, event_id: int, **columns) -> None:
    with db_of(hub_settings) as db:
        db.execute(update(Event).where(Event.id == event_id).values(**columns))
        db.commit()


def file_state(hub_settings, file_id: int) -> FileState:
    with db_of(hub_settings) as db:
        return db.get(PhotoFile, file_id).state


def first_file(hub, event, kind="jpeg") -> dict:
    return next(f for f in files_of(hub, event["id"]) if f["kind"] == kind)


def do_import(card, event_id, live_hub, storage, **options):
    """Import a card through the real importer and hub; fail unless it finished cleanly."""
    from pics.importer.hub_client import HubClient
    from pics.importer.pipeline import Status, run_import
    from tests.conftest import FACE_MODELS, OWNER_PW

    status = Status()
    run_import(card, event_id, HubClient(live_hub, OWNER_PW), storage, FACE_MODELS, status, **options)
    assert status.errors == [] and status.phase == "done", status
    return status
