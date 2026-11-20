"""Importer behaviours that the end-to-end import test doesn't reach: starting twice, scanning a card, reindex."""

import threading

import httpx
from fastapi.testclient import TestClient

from pics.config import ImporterSettings
from pics.importer import app as importer_app
from pics.importer.hub_client import HubClient
from pics.importer.pipeline import Phase
from pics.importer.reindex import reindex
from tests.conftest import FACE_MODELS as MODELS
from tests.conftest import OWNER_PW, make_photo, needs_exiftool, needs_face_models


def importer_client(live_hub, cp_settings, tmp_path) -> TestClient:
    settings = ImporterSettings.model_construct(hub_url=live_hub, hub_password=OWNER_PW, nas_mount=None, port=0)
    return TestClient(importer_app.create_app(settings, cp_settings, tmp_path))


def test_a_second_start_while_one_is_running_is_refused(live_hub, cp_settings, tmp_path, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(importer_app, "run_import", lambda *args, **kwargs: release.wait(10))
    client = importer_client(live_hub, cp_settings, tmp_path)
    body = {"path": str(tmp_path), "event_id": 1}
    try:
        assert client.post("/api/import/start", json=body).status_code == 202
        assert client.post("/api/import/start", json=body).status_code == 409
    finally:
        release.set()


def test_simultaneous_starts_begin_exactly_one_import(live_hub, cp_settings, tmp_path, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(importer_app, "run_import", lambda *args, **kwargs: release.wait(10))
    client = importer_client(live_hub, cp_settings, tmp_path)
    body = {"path": str(tmp_path), "event_id": 1}
    codes = []
    try:
        threads = [threading.Thread(target=lambda: codes.append(client.post("/api/import/start", json=body).status_code)) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        release.set()
    assert sorted(codes) == [202] + [409] * 7


def test_stopping_an_import_that_already_ended_is_not_an_error(live_hub, cp_settings, tmp_path, monkeypatch):
    monkeypatch.setattr(importer_app, "run_import", lambda *args, **kwargs: setattr(args[-1], "phase", Phase.done))
    client = importer_client(live_hub, cp_settings, tmp_path)
    client.post("/api/import/start", json={"path": str(tmp_path), "event_id": 1})
    r = client.post("/api/import/stop")
    assert r.status_code == 202 and r.json()["phase"] == "done" and not r.json()["aborted"]


@needs_exiftool
def test_scan_counts_what_the_import_would_take(live_hub, cp_settings, tmp_path):
    card = tmp_path / "DCIM"
    make_photo(card / "100NIKON" / "DSC_0001.JPG")
    make_photo(card / ".thumbnails" / "DSC_0001.JPG")  # a hidden folder: the import skips it
    (card / "100NIKON" / ".hidden.JPG").write_bytes(b"x")
    client = importer_client(live_hub, cp_settings, tmp_path)
    r = client.post("/api/import/scan", json={"path": str(card)}).json()
    assert (r["jpegs"], r["raws"]) == (1, 0)
    assert r["bytes"] == (card / "100NIKON" / "DSC_0001.JPG").stat().st_size


@needs_exiftool
@needs_face_models
def test_reindex_rebuilds_events_from_folders_and_leaves_photos_private(live_hub, cp_settings, storage, tmp_path):
    mount = tmp_path / "mount"
    make_photo(mount / "2026-10-03 Championship game" / "DSC_0001.JPG")
    make_photo(mount / "Misc shots" / "DSC_0002.JPG", color=(20, 90, 200))
    (mount / "Emptied").mkdir()
    # A trailing slash on the volume root must not stop an existing event being recognised
    slashed = storage.__class__(cp_settings.model_copy(update={"root": cp_settings.root + "/"}))
    hub = HubClient(live_hub, OWNER_PW)

    reindex(mount, hub, slashed, MODELS)
    reindex(mount, hub, slashed, MODELS)  # a second run finds both events already there

    owner = httpx.Client(base_url=live_hub, headers={"Authorization": f"Bearer {OWNER_PW}"})
    events = {e["name"]: e for e in owner.get("/api/events").json()}
    assert set(events) == {"Championship game", "Misc shots"}  # the empty folder made no event
    assert events["Championship game"]["date"] == "2026-10-03"
    for event in events.values():
        photos = owner.get(f"/api/events/{event['id']}/photos").json()
        assert len(photos) == 1
        assert photos[0]["decision"] == "undecided" and not photos[0]["shared"]
