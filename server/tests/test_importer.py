"""Importer behaviours that the end-to-end import test doesn't reach: starting twice, scanning a card, bad files,
a hub that goes away, reindex."""

import hashlib
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

from pics.importer import app as importer_app
from pics.importer import pipeline
from pics.importer.hub_client import HubClient
from pics.importer.pipeline import Phase, Status, run_import
from pics.importer.reindex import reindex
from tests.conftest import FACE_MODELS as MODELS
from tests.conftest import OWNER_PW, make_photo, needs_exiftool, needs_face_models
from tests.helpers import ingest


@pytest.fixture
def importer(importer_settings, cp_settings, tmp_path) -> TestClient:
    return TestClient(importer_app.create_app(importer_settings, cp_settings, tmp_path), base_url="http://127.0.0.1")


def test_a_second_start_while_one_is_running_is_refused(importer, tmp_path, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(importer_app, "run_import", lambda *args, **kwargs: release.wait(10))
    body = {"path": str(tmp_path), "event_id": 1}
    try:
        assert importer.post("/api/import/start", json=body).status_code == 202
        assert importer.post("/api/import/start", json=body).status_code == 409
    finally:
        release.set()


def test_simultaneous_starts_begin_exactly_one_import(importer, tmp_path, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(importer_app, "run_import", lambda *args, **kwargs: release.wait(10))
    body = {"path": str(tmp_path), "event_id": 1}
    codes = []
    try:
        threads = [threading.Thread(target=lambda: codes.append(importer.post("/api/import/start", json=body).status_code)) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        release.set()
    assert sorted(codes) == [202] + [409] * 7


def test_stopping_an_import_that_already_ended_is_not_an_error(importer, tmp_path, monkeypatch):
    monkeypatch.setattr(importer_app, "run_import", lambda *args, **kwargs: setattr(args[-1], "phase", Phase.done))
    importer.post("/api/import/start", json={"path": str(tmp_path), "event_id": 1})
    r = importer.post("/api/import/stop")
    assert r.status_code == 202 and r.json()["phase"] == "done" and not r.json()["aborted"]


@needs_exiftool
def test_scan_counts_what_the_import_would_take(importer, tmp_path):
    card = tmp_path / "DCIM"
    make_photo(card / "100NIKON" / "DSC_0001.JPG")
    make_photo(card / ".thumbnails" / "DSC_0001.JPG")  # a hidden folder: the import skips it
    (card / "100NIKON" / ".hidden.JPG").write_bytes(b"x")
    r = importer.post("/api/import/scan", json={"path": str(card)}).json()
    assert (r["jpegs"], r["raws"]) == (1, 0)
    assert r["bytes"] == (card / "100NIKON" / "DSC_0001.JPG").stat().st_size


def test_a_page_on_another_site_cannot_reach_the_importer(importer):
    # DNS rebinding: a website points its own name at 127.0.0.1, so its requests carry that name
    assert importer.get("/api/import/browse", headers={"Host": "evil.example"}).status_code == 400
    assert importer.get("/api/import/browse", headers={"Host": "localhost:5180"}).status_code == 200


def test_a_folder_the_computer_wont_open_is_explained(importer, tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir(mode=0)
    try:
        answers = [
            importer.get("/api/import/browse", params={"path": str(locked)}),
            importer.post("/api/import/scan", json={"path": str(locked)}),
            importer.post("/api/import/start", json={"path": str(locked), "event_id": 1}),
        ]
    finally:
        locked.chmod(0o700)
    assert [r.status_code for r in answers] == [403] * 3
    assert all(str(locked) in r.json()["detail"] for r in answers)


@needs_exiftool
@needs_face_models
def test_files_that_cannot_be_read_or_decoded_are_reported_and_the_rest_is_imported(live_hub, owner, storage, tmp_path):
    event = owner.post("/api/events", json={"name": "Bad card", "date": "2026-10-03"}).json()
    card = tmp_path / "card"
    make_photo(card / "GOOD.JPG")
    (card / "BROKEN.JPG").write_bytes(b"not a picture")
    (card / "UNREADABLE.JPG").write_bytes(b"a bad sector")
    (card / "UNREADABLE.JPG").chmod(0)

    status = Status()
    run_import(card, event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, status)

    assert (status.phase, status.total, status.analyzed, status.failed) == (Phase.done, 3, 1, 2)
    assert sorted(e.split(":")[0] for e in status.errors) == ["BROKEN", "UNREADABLE"]
    assert [p["stem"] for p in owner.get(f"/api/events/{event['id']}/photos").json()] == ["GOOD"]


@needs_exiftool
def test_the_hub_going_away_while_a_file_joins_its_photo_is_one_error(live_hub, owner, storage, tmp_path):
    event = owner.post("/api/events", json={"name": "Dropped", "date": "2026-10-03"}).json()
    card = tmp_path / "card"
    card.mkdir()
    (card / "A.NEF").write_bytes(b"raw")
    (card / "A.JPG").write_bytes(b"a jpeg added later")
    assert ingest(owner, event["id"], stem="A", kinds=("raw",), sha256s={"raw": hashlib.sha256(b"raw").hexdigest()}).is_success

    def drop_add_files(request: httpx.Request) -> None:
        if request.url.path.endswith("/files"):
            raise httpx.ConnectError("connection refused")

    hub = HubClient(live_hub, OWNER_PW)
    hub._http.event_hooks["request"].append(drop_add_files)
    status = Status()
    run_import(card, event["id"], hub, storage, MODELS, status)

    assert (status.phase, status.uploaded) == (Phase.done, 1)  # the RAW still resumed
    assert len(status.errors) == 1 and "can't reach the hub" in status.errors[0]


@needs_exiftool
def test_an_interrupted_import_leaves_no_thread_uploading(live_hub, owner, storage, tmp_path, monkeypatch):
    event = owner.post("/api/events", json={"name": "Ctrl-C", "date": "2026-10-03"}).json()
    make_photo(tmp_path / "card" / "A.JPG")

    def ctrl_c(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(pipeline, "_analyze_one", ctrl_c)
    before = set(threading.enumerate())
    with pytest.raises(KeyboardInterrupt):
        run_import(tmp_path / "card", event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, Status())
    left = set(threading.enumerate()) - before
    assert [t for t in left if not t.name.startswith("AnyIO")] == []  # those belong to the test's own hub


@needs_exiftool
@needs_face_models
def test_reindex_rebuilds_events_from_folders_and_leaves_photos_private(live_hub, owner, cp_settings, storage, tmp_path):
    mount = tmp_path / "mount"
    make_photo(mount / "2026-10-03 Championship game" / "DSC_0001.JPG")
    make_photo(mount / "Misc shots" / "DSC_0002.JPG", color=(20, 90, 200))
    (mount / "Emptied").mkdir()
    # A trailing slash on the volume root must not stop an existing event being recognised
    slashed = storage.__class__(cp_settings.model_copy(update={"root": cp_settings.root + "/"}))
    hub = HubClient(live_hub, OWNER_PW)

    # What a run that stopped right after creating the event leaves: the next one must still fill it
    hub.create_event("Championship game", "2026-10-03", folder="2026-10-03 Championship game")

    assert reindex(mount, hub, slashed, MODELS) == 0
    assert reindex(mount, hub, slashed, MODELS) == 0  # everything is registered: nothing changes

    events = {e["name"]: e for e in owner.get("/api/events").json()}
    assert set(events) == {"Championship game", "Misc shots"}  # the empty folder made no event
    assert events["Championship game"]["date"] == "2026-10-03"
    for event in events.values():
        photos = owner.get(f"/api/events/{event['id']}/photos").json()
        assert len(photos) == 1
        assert photos[0]["decision"] == "undecided" and not photos[0]["shared"]
