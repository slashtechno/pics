"""Ingest: duplicates, camera rating, mark-uploaded, late files, forgetting and adopting pending uploads, apply after a crash."""

import base64
from types import SimpleNamespace

import pytest

from pics.hub.photos.models import FileState, PhotoFile
from pics.hub.trash.plan import trash_path
from pics.storage import join
from tests.helpers import db_of, file_state, files_of, first_file, flag_event, ingest, jpeg_bytes, register, store


def test_camera_rating_seeds_rating_and_duplicates_are_refused(hub, event):
    pid = register(hub, event["id"])
    photo = hub.get(f"/api/events/{event['id']}/photos").json()[0]
    assert (photo["id"], photo["rating"], photo["camera_rating"]) == (pid, 2, 2)
    known = hub.post("/api/ingest/known", json={"sha256": ["a-jpeg", "zzz"]}).json()
    assert [k["sha256"] for k in known] == ["a-jpeg"] and known[0]["uploaded"] is False
    r = ingest(hub, event["id"], stem="X", sha="a", kinds=("jpeg",))
    assert r.status_code == 409


def test_apply_finishes_a_move_that_happened_before_the_crash(hub, event, storage, tmp_path, cp_settings):
    pid = register(hub, event["id"], decision="keep_jpeg")
    paths = store(hub, storage, tmp_path, event, pid)
    raw = next(f for f in files_of(hub, event["id"]) if f["kind"] == "raw")
    # The NAS move happened, then the hub died before recording it
    storage.move(
        storage.at(paths["raw"]), storage.at_trash(trash_path(SimpleNamespace(id=raw["id"], path=paths["raw"])))
    )

    result = hub.post(f"/api/events/{event['id']}/apply", json={"trash_count": 1}).json()
    assert result == {"trashed": 1, "restored": 0, "errors": []}
    assert hub.get("/api/trash").json()["file_count"] == 1


def test_dropping_pending_uploads(hub, event):
    register(hub, event["id"])  # registered, never uploaded: the crashed-and-not-resuming case
    r = hub.delete(f"/api/events/{event['id']}/pending")
    assert r.status_code == 200, r.text
    assert r.json() == {"adopted": 0, "dropped_files": 2, "dropped_photos": 1, "event_gone": True}
    assert hub.get("/api/events").json() == []  # the now-empty event went too
    assert hub.delete(f"/api/events/{event['id']}/pending").status_code == 404


def test_dropping_pending_keeps_photos_that_have_files(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], decision="keep_both", kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)  # the JPEG arrived
    # the late-file seam: a RAW the pair gained later, waiting for its upload
    r = hub.post(
        f"/api/ingest/photos/{pid}/files",
        json=[{"kind": "raw", "name": "late-arrived.NEF", "size": 1, "sha256": "late-arrived"}],
    )
    assert r.status_code == 200, r.text
    out = hub.delete(f"/api/events/{event['id']}/pending").json()
    assert out == {"adopted": 0, "dropped_files": 1, "dropped_photos": 0, "event_gone": False}
    names = {f["name"] for f in hub.get(f"/api/events/{event['id']}/photos").json()[0]["files"]}
    assert names == {"DSC_1.jpeg"}  # the photo keeps what arrived


def test_reporting_an_upload_twice_changes_nothing(hub, event, hub_settings):
    """The importer retries a report whose answer it lost."""
    pid = register(hub, event["id"], kinds=("jpeg",))
    fid = files_of(hub, event["id"], pid)[0]["id"]
    for _ in range(2):
        assert hub.post(f"/api/ingest/files/{fid}/uploaded", json={"path": "ev/DSC_1.jpeg"}).status_code == 204
    with db_of(hub_settings) as db:
        row = db.get(PhotoFile, fid)
        assert (row.state, row.path, row.trash_path) == (FileState.present, "ev/DSC_1.jpeg", None)


def test_the_forget_adopts_files_that_landed_on_the_nas(hub, event, storage, tmp_path):
    """The owner's report: 'pending' was never proof of absence. A RAW uploaded but never marked —
    because the importer crashed between the upload and the mark — must be adopted, not forgotten."""
    pid = register(hub, event["id"], stem="HALF", sha="hx")
    files = files_of(hub, event["id"], pid)
    jpeg = next(f for f in files if f["kind"] == "jpeg")
    raw = next(f for f in files if f["kind"] == "raw")
    # upload and mark the JPEG properly; upload the RAW but crash before the mark
    local = tmp_path / "HALF.jpg"
    local.write_bytes(jpeg_bytes())
    jpeg_path = storage.relative(storage.upload(local, join(storage.at(event["folder"]), jpeg["name"])).path)
    local2 = tmp_path / "HALF.raw"
    local2.write_bytes(b".")  # the row was registered as 1 byte, and size is part of the match
    storage.upload(local2, join(storage.at(event["folder"]), raw["name"]))
    hub.post(f"/api/ingest/files/{jpeg['id']}/uploaded", json={"path": jpeg_path})

    forecast = hub.get(f"/api/events/{event['id']}/pending").json()
    assert forecast == {"arrived": 1, "forgotten": 0, "doomed": []}  # the RAW is on the NAS: kept

    out = hub.delete(f"/api/events/{event['id']}/pending").json()
    assert out == {"adopted": 1, "dropped_files": 0, "dropped_photos": 0, "event_gone": False}
    rawf = next(f for f in files_of(hub, event["id"], pid) if f["kind"] == "raw")
    assert rawf["state"] == "present"  # on the NAS, and now the hub knows it


def test_the_forget_names_photos_it_would_delete_entirely(hub, event):
    register(hub, event["id"], stem="GONE", sha="gz")  # nothing ever arrived
    forecast = hub.get(f"/api/events/{event['id']}/pending").json()
    assert forecast == {"arrived": 0, "forgotten": 2, "doomed": ["GONE"]}
    out = hub.delete(f"/api/events/{event['id']}/pending").json()
    assert out == {"adopted": 0, "dropped_files": 2, "dropped_photos": 1, "event_gone": True}
    assert hub.get(f"/api/events/{event['id']}/pending").status_code == 404  # gone entirely, event with it


def test_a_stale_mark_uploaded_does_not_revive_a_trashed_or_purged_file(
    hub, event, storage, tmp_path, hub_settings
):
    pid = register(hub, event["id"], decision="keep_jpeg")
    paths = store(hub, storage, tmp_path, event, pid)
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


# --- deleted and canary galleries are read-only ------------------------------------------------------


def test_ingest_attaches_nothing_to_a_deleted_or_canary_event(hub, event, hub_settings):
    pid = register(hub, event["id"], kinds=("jpeg",))
    jpeg = first_file(hub, event)
    new_file = [{"kind": "raw", "name": "X.NEF", "size": 1, "sha256": "x-raw"}]
    for flag in ({"deleted": True}, {"is_canary": True}):
        flag_event(hub_settings, event["id"], deleted=False, is_canary=False)
        flag_event(hub_settings, event["id"], **flag)
        assert hub.post(f"/api/ingest/photos/{pid}/files", json=new_file).status_code == 404
        assert hub.post(f"/api/ingest/files/{jpeg['id']}/uploaded", json={"path": "x"}).status_code == 404
        with pytest.raises(AssertionError):  # register() asserts a 200
            register(hub, event["id"], stem="NEW", sha="new")


# --- names and ids ---------------------------------------------------------------------------------


def test_a_face_embedding_must_be_512_float32s(hub, event):
    def face(embedding_b64):
        return [{"box": [0, 0, 1, 1], "score": 0.9, "embedding_b64": embedding_b64}]

    for bad in ("AAAA", "not base64!!", base64.b64encode(bytes(4096)).decode()):
        assert ingest(hub, event["id"], stem="F", sha="f", kinds=("jpeg",), faces=face(bad)).status_code == 422, bad
    good = ingest(hub, event["id"], stem="F", sha="f", kinds=("jpeg",), faces=face(base64.b64encode(bytes(2048)).decode()))
    assert good.status_code == 200, good.text


def test_a_full_path_is_refused_so_an_old_importer_cannot_write_one_back(hub, event):
    pid = register(hub, event["id"], kinds=("jpeg",))
    fid = files_of(hub, event["id"], pid)[0]["id"]
    for path in ("/photos/ev/DSC_1.jpeg", "../DSC_1.jpeg"):
        assert hub.post(f"/api/ingest/files/{fid}/uploaded", json={"path": path}).status_code == 422
