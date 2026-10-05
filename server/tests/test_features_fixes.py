"""Regression tests for the feature-module fixes: restore, stale importer marks, read-only deleted and
canary galleries, name and id validation, the purge loop's logging, the sweep's retries."""

import logging
from datetime import datetime

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from pics.copyparty import CopypartyError
from pics.hub.db import make_engine
from pics.hub.events.models import Event
from pics.hub.photos.models import FileState, PhotoFile
from pics.hub.trash.purge import sweep_incoming
from tests.test_hub_api import jpeg_bytes, register, store


def db_of(hub_settings) -> Session:
    return Session(bind=make_engine(hub_settings.data_dir))


def flag_event(hub_settings, event_id: int, **columns) -> None:
    with db_of(hub_settings) as db:
        db.execute(update(Event).where(Event.id == event_id).values(**columns))
        db.commit()


def file_state(hub_settings, file_id: int) -> FileState:
    with db_of(hub_settings) as db:
        return db.get(PhotoFile, file_id).state


def first_file(hub, event, kind="jpeg") -> dict:
    return next(f for f in hub.get(f"/api/events/{event['id']}/photos").json()[0]["files"] if f["kind"] == kind)


# --- restore_event ---------------------------------------------------------------------------------


def test_restore_stays_deleted_until_every_kept_file_is_back(hub, event, copyparty, tmp_path, copyparty_server):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, copyparty, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    for f in (copyparty_server["disk"].parent / "photos-trash").rglob("*-DSC_1.jpeg"):
        f.unlink()  # the trashed copy is gone, so the move back fails

    out = hub.post(f"/api/events/{event['id']}/restore").json()
    assert out["errors"] and out["deleted"] is True
    assert hub.get("/api/events").json() == []  # still hidden: nothing came back
    assert [e["id"] for e in hub.get("/api/events", params={"include_deleted": True}).json()] == [event["id"]]


def test_a_clean_restore_reports_no_errors(hub, event, copyparty, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, copyparty, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    out = hub.post(f"/api/events/{event['id']}/restore").json()
    assert out["errors"] == [] and out["deleted"] is False


# --- mark_uploaded ---------------------------------------------------------------------------------


def test_a_stale_mark_uploaded_does_not_revive_a_trashed_or_purged_file(
    hub, event, copyparty, tmp_path, hub_settings
):
    pid = register(hub, event["id"], decision="keep_jpeg")
    paths = store(hub, copyparty, tmp_path, event, pid)
    hub.post(f"/api/events/{event['id']}/apply", json={"trash_count": 1})
    raw = first_file(hub, event, "raw")
    assert raw["state"] == "trashed"

    r = hub.post(f"/api/ingest/files/{raw['id']}/uploaded", json={"path": paths["raw"]})
    assert r.status_code == 409
    assert file_state(hub_settings, raw["id"]) == FileState.trashed

    with db_of(hub_settings) as db:
        db.get(PhotoFile, raw["id"]).state = FileState.deleted
        db.commit()
    assert hub.post(f"/api/ingest/files/{raw['id']}/uploaded", json={"path": paths["raw"]}).status_code == 409
    assert file_state(hub_settings, raw["id"]) == FileState.deleted


def test_mark_uploaded_is_idempotent_for_a_present_file(hub, event, copyparty, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    paths = store(hub, copyparty, tmp_path, event, pid)
    jpeg = first_file(hub, event)
    assert hub.post(f"/api/ingest/files/{jpeg['id']}/uploaded", json={"path": paths["jpeg"]}).status_code == 204
    assert first_file(hub, event)["state"] == "present"


# --- deleted and canary galleries are read-only ------------------------------------------------------


def test_photos_of_a_deleted_gallery_cannot_be_edited_but_can_be_read(hub, event, copyparty, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    other = hub.post("/api/events", json={"name": "Live", "date": "2026-10-04"}).json()
    live = register(hub, other["id"], stem="LIVE", sha="live", kinds=("jpeg",))
    store(hub, copyparty, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})

    r = hub.patch(f"/api/photos/{pid}", json={"rating": 5})
    assert r.status_code == 404 and r.json()["detail"] == "No such photo"
    r = hub.post("/api/photos/bulk", json={"photo_ids": [live, pid], "decision": "reject"})
    assert r.status_code == 404 and r.json()["detail"] == "No such photo"
    assert hub.get(f"/api/events/{other['id']}/photos").json()[0]["decision"] == "undecided"  # nothing applied
    assert hub.get(f"/api/photos/{pid}/preview/thumb").status_code == 200  # reads are unchanged


def test_photos_of_a_canary_event_cannot_be_edited(hub, event, hub_settings):
    pid = register(hub, event["id"], kinds=("jpeg",))
    flag_event(hub_settings, event["id"], is_canary=True)
    assert hub.patch(f"/api/photos/{pid}", json={"rating": 5}).status_code == 404
    assert hub.post("/api/photos/bulk", json={"photo_ids": [pid], "shared": True}).status_code == 404
    assert hub.get(f"/api/photos/{pid}/export/small").status_code == 404


def test_ingest_attaches_nothing_to_a_deleted_or_canary_event(hub, event, hub_settings):
    pid = register(hub, event["id"], kinds=("jpeg",))
    jpeg = first_file(hub, event)
    new_file = [{"kind": "raw", "name": "X.NEF", "size": 1, "sha256": "x-raw"}]
    for flag in ({"deleted": True}, {"is_canary": True}):
        flag_event(hub_settings, event["id"], deleted=False, is_canary=False)
        flag_event(hub_settings, event["id"], **flag)
        assert hub.post(f"/api/ingest/photos/{pid}/files", json=new_file).status_code == 404
        assert hub.post(f"/api/ingest/files/{jpeg['id']}/uploaded", json={"path": "/x"}).status_code == 404
        with pytest.raises(AssertionError):  # register() asserts a 200
            register(hub, event["id"], stem="NEW", sha="new")


# --- names and ids ---------------------------------------------------------------------------------


def test_an_event_name_cannot_be_blank(hub, event, hub_settings):
    for name in ("", "   "):
        assert hub.post("/api/events", json={"name": name, "date": "2026-10-03"}).status_code == 422
        assert hub.patch(f"/api/events/{event['id']}", json={"name": name}).status_code == 422
    # an event that already has an empty name can't be deleted by leaving the confirmation empty
    with db_of(hub_settings) as db:
        db.execute(update(Event).where(Event.id == event["id"]).values(name=""))
        db.commit()
    assert hub.delete(f"/api/events/{event['id']}").status_code == 400


def test_export_ids_accept_only_ascii_digits_and_a_bounded_count(hub, event, copyparty, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, copyparty, tmp_path, event, pid)
    url = f"/api/events/{event['id']}/export"
    assert hub.get(url, params={"target": "small", "ids": f"²,{pid}"}).status_code == 200
    assert hub.get(url, params={"target": "small", "ids": "²"}).status_code == 404
    too_many = ",".join(["1"] * 6000)
    assert hub.get(url, params={"target": "small", "ids": too_many}).status_code == 422


# --- purge loop and sweep --------------------------------------------------------------------------


def test_the_purge_cycle_logs_what_it_could_not_delete(hub, event, copyparty, tmp_path, hub_settings, caplog):
    from pics.hub.deps import Previews
    from pics.hub.trash.purge import purge_cycle

    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, copyparty, tmp_path, event, pid)
    jpeg = first_file(hub, event)
    with db_of(hub_settings) as db:
        f = db.get(PhotoFile, jpeg["id"])
        f.state, f.trash_path, f.trashed_at = FileState.trashed, "/photos/not-the-trash/x.jpg", datetime(2000, 1, 1)
        db.commit()

    sessions = lambda: db_of(hub_settings)  # noqa: E731 - the cycle only calls it as a context manager
    with caplog.at_level(logging.WARNING):
        purge_cycle(sessions, copyparty, Previews(hub_settings.data_dir), hub_settings.model_copy(update={"trash_days": 1}))
    assert "refusing to delete outside the trash volume" in caplog.text


class _FailingCopyparty:
    root, trash_root = "/photos/t", "/photos-trash/t"

    def __init__(self, taken: bool):
        self.taken, self.moves = taken, 0

    def list_files(self, folder):
        return [{"name": "a.jpg", "ts": 0}]

    def move(self, src, dest):
        self.moves += 1
        raise CopypartyError("boom")

    def exists(self, path):
        return self.taken


def test_the_sweep_retries_only_when_the_destination_name_is_taken():
    broken = _FailingCopyparty(taken=False)
    assert sweep_incoming(broken) == 0 and broken.moves == 1  # a real failure: not 20 more tries
    crowded = _FailingCopyparty(taken=True)
    assert sweep_incoming(crowded) == 0 and crowded.moves == 20


# --- face embeddings -------------------------------------------------------------------------------


def test_a_face_embedding_must_be_512_float32s(hub, event):
    import base64

    from pics.hub.ingest.schemas import FileIn, PhotoIn

    photo = PhotoIn(
        event_id=event["id"], stem="F", captured_at=None, camera="", serial="", camera_rating=0, exposure="ok",
        mean_luma=0, sharpness=0, dhash=0, faces=[], numbers=[],
        files=[FileIn(kind="jpeg", name="F.jpg", size=1, sha256="f-jpeg")],
    ).model_dump()
    files = {"thumb": ("t", jpeg_bytes()), "large": ("l", jpeg_bytes())}
    import json

    for bad in ("AAAA", "not base64!!", base64.b64encode(bytes(4096)).decode()):
        photo["faces"] = [{"box": [0, 0, 1, 1], "score": 0.9, "embedding_b64": bad}]
        r = hub.post("/api/ingest/photos", data={"meta": json.dumps(photo, default=str)}, files=files)
        assert r.status_code == 422, bad
    photo["faces"] = [{"box": [0, 0, 1, 1], "score": 0.9, "embedding_b64": base64.b64encode(bytes(2048)).decode()}]
    r = hub.post("/api/ingest/photos", data={"meta": json.dumps(photo, default=str)}, files=files)
    assert r.status_code == 200, r.text
