"""Importer behaviours that the end-to-end import test doesn't reach: starting twice, scanning a card, reindex."""

import threading
from datetime import timedelta

import httpx
from fastapi.testclient import TestClient

from pics.config import ImporterSettings
from pics.importer import app as importer_app
from pics.importer.hub_client import HubClient
from pics.importer.pipeline import Status, run_import
from pics.importer.reindex import reindex
from pics.storage import join, open_storage
from tests.conftest import CARD_START, OWNER_PW, make_photo, needs_exiftool, needs_face_models
from tests.conftest import FACE_MODELS as MODELS
from tests.helpers import do_import, files_of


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


@needs_exiftool
@needs_face_models
def test_a_file_added_by_hand_to_an_events_folder_is_picked_up_in_place(
    card, live_hub, cp_settings, copyparty_server, tmp_path
):
    """Dropping a photo into copyparty doesn't tell the hub. Importing that event's folder from where the volume
    is mounted registers just the new file, where it already is, and leaves every known file alone."""
    owner = httpx.Client(base_url=live_hub, headers={"Authorization": f"Bearer {OWNER_PW}"})
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    mount = copyparty_server["disk"] / cp_settings.root.rsplit("/", 1)[1]  # where this test's /photos/<x> is on disk
    storage = open_storage(cp_settings, mount)
    do_import(card, event["id"], live_hub, storage)

    late = make_photo(tmp_path / "late" / "DSC_0099.JPG", color=(10, 200, 10), when=CARD_START + timedelta(minutes=5))
    by_hand = storage.upload(late, join(event["folder"], "DSC_0099.JPG")).path

    status = Status()
    run_import(mount / event["folder"].removeprefix(cp_settings.root + "/"), event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, status)

    assert (status.errors, status.analyzed, status.skipped, status.uploaded) == ([], 1, 6, 0)
    new = next(f for f in files_of(owner, event["id"]) if f["name"] == "DSC_0099.JPG")
    assert new["state"] == "present"
    assert sorted(f.name for f in storage.list_files(event["folder"])).count("DSC_0099.JPG") == 1  # not uploaded twice
    assert by_hand == join(event["folder"], "DSC_0099.JPG")
