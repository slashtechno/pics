"""The whole path, across every seam for real: memory card -> importer -> hub (HTTP) -> copyparty,
then cull, apply, restore, and a stranger's selfie search and download."""

import io
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from pics.analysis import faces
from pics.importer import pipeline
from pics.importer.hub_client import HubClient
from pics.importer.pipeline import Status, run_import
from tests.conftest import FACE_MODELS as MODELS
from tests.conftest import OWNER_PW, make_photo, make_raw_for, needs_exiftool, needs_face_models

pytestmark = [needs_exiftool, needs_face_models]

T0 = datetime(2026, 10, 3, 18, 0, 0)


# insightface's own sample: a group photo, so no real photos ship with the tests
@pytest.fixture
def group_photo() -> Image.Image:
    from insightface.data import get_image

    return Image.fromarray(get_image("t1")[:, :, ::-1])


@pytest.fixture
def card(tmp_path, group_photo) -> Path:
    dcim = tmp_path / "card" / "DCIM"
    a, b = dcim / "100NIKON", dcim / "101NIKON"
    make_raw_for(make_photo(a / "DSC_0001.JPG", base=group_photo, when=T0, rating=3))
    make_photo(a / "DSC_0002.JPG", when=T0 + timedelta(seconds=10), text="23", color=(150, 40, 40))
    make_photo(a / "DSC_0003.JPG", when=T0 + timedelta(seconds=10), subsec="20", text="23", color=(150, 40, 40))
    make_photo(a / "DSC_0004.JPG", when=T0 + timedelta(seconds=30), color=(4, 4, 4))
    make_photo(a / "DSC_0005.JPG", when=T0 + timedelta(seconds=60), color=(90, 140, 90))
    # The counter wrapped onto a new folder: same name, different photo
    make_photo(b / "DSC_0005.JPG", when=T0 + timedelta(seconds=90), color=(90, 90, 160))
    return dcim


@pytest.fixture
def owner(live_hub) -> TestClient:
    from httpx import Client

    return Client(base_url=live_hub, headers={"Authorization": f"Bearer {OWNER_PW}"})


def do_import(card, event_id, live_hub, storage) -> Status:
    status = Status()
    run_import(card, event_id, HubClient(live_hub, OWNER_PW), storage, MODELS, status)
    assert status.errors == [] and status.phase == "done", status
    return status


def by_stem(owner, event_id) -> dict:
    return {
        p["stem"] + ("" if p["stem"] != "DSC_0005" else str(i)): p
        for i, p in enumerate(owner.get(f"/api/events/{event_id}/photos").json())
    }


def test_import_cull_apply_share(card, live_hub, owner, storage, hub_settings):
    event = owner.post("/api/events", json={"name": "Final", "date": "2026-10-03"}).json()
    status = do_import(card, event["id"], live_hub, storage)
    assert (status.total, status.uploaded, status.skipped) == (6, 7, 0)

    photos = by_stem(owner, event["id"])
    p1 = photos["DSC_0001"]
    assert p1["camera_rating"] == 3 and p1["face_count"] >= 4
    assert {f["kind"] for f in p1["files"]} == {"jpeg", "raw"}
    assert photos["DSC_0002"]["burst_id"] == photos["DSC_0003"]["burst_id"] is not None
    assert "23" in photos["DSC_0002"]["numbers"]
    assert photos["DSC_0004"]["exposure"] == "under"
    assert all(f["state"] == "present" for p in photos.values() for f in p["files"])

    names = {f.name for f in storage.list_files(event["folder"])}
    assert {"DSC_0001.JPG", "DSC_0001.NEF", "DSC_0005.JPG"} <= names
    assert any(n.startswith("DSC_0005-") for n in names)  # the clash kept both, under a new name
    assert storage.list_files(f"{storage.root}/_incoming") == []  # everything verified and moved

    # Importing the same card again changes nothing
    again = do_import(card, event["id"], live_hub, storage)
    assert (again.skipped, again.uploaded) == (6, 0)

    # Cull: drop the RAW of a keeper, reject a dark frame, then review and apply
    owner.patch(f"/api/photos/{p1['id']}", json={"decision": "keep_jpeg"})
    owner.patch(f"/api/photos/{photos['DSC_0004']['id']}", json={"decision": "reject"})
    plan = owner.get(f"/api/events/{event['id']}/plan").json()
    assert (plan["trash_count"], plan["restore_count"]) == (2, 0)
    assert (
        owner.post(f"/api/events/{event['id']}/apply", json={"trash_count": 1, "restore_count": 0}).status_code == 409
    )
    result = owner.post(f"/api/events/{event['id']}/apply", json={"trash_count": 2, "restore_count": 0}).json()
    assert result == {"trashed": 2, "restored": 0, "errors": []}
    names = {f.name for f in storage.list_files(event["folder"])}
    assert "DSC_0001.NEF" not in names and "DSC_0001.JPG" in names
    trash_folder = f"{storage.trash_root}/{event['folder'].rsplit('/', 1)[1]}"
    assert len(storage.list_files(trash_folder)) == 2

    # Change of mind: back from the trash
    owner.patch(f"/api/photos/{p1['id']}", json={"decision": "keep_both"})
    result = owner.post(f"/api/events/{event['id']}/apply", json={"trash_count": 0, "restore_count": 1}).json()
    assert result["restored"] == 1
    assert "DSC_0001.NEF" in {f.name for f in storage.list_files(event["folder"])}

    # Empty the trash: the dark frame goes for good; it must not come back on a re-import
    trash = owner.get("/api/trash").json()
    assert trash["file_count"] == 1 and trash["grace_days"] == 14
    assert owner.post("/api/trash/empty", json={"file_count": 5}).status_code == 409
    assert owner.post("/api/trash/empty", json={"file_count": 1}).json() == {"deleted": 1, "errors": []}
    assert storage.list_files(trash_folder) == []
    assert do_import(card, event["id"], live_hub, storage).skipped == 6

    # A stranger finds themselves by selfie and downloads, but only once the photo is shared
    owner.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    owner.patch(f"/api/photos/{p1['id']}", json={"shared": True})
    (hub_settings.data_dir / "models").symlink_to(MODELS)
    face = faces.largest(faces.detect(Image.open(card / "100NIKON" / "DSC_0001.JPG"), MODELS))
    group = Image.open(card / "100NIKON" / "DSC_0001.JPG")
    x, y, w, h = face.box
    W, H = group.size
    selfie = group.crop((int((x - w / 2) * W), int((y - h / 2) * H), int((x + 1.5 * w) * W), int((y + 1.5 * h) * H)))
    buf = io.BytesIO()
    selfie.resize((selfie.width * 3, selfie.height * 3)).save(buf, "JPEG")
    token = event["share_url"].rsplit("/", 1)[1]
    from httpx import Client

    stranger = Client(base_url=live_hub)
    found = stranger.post(f"/api/share/{token}/search/selfie", files={"selfie": ("me.jpg", buf.getvalue())}).json()
    assert "photos" in found, found
    assert len(found["photos"]) == 1 and found["photos"][0]["score"] > 0.6
    photo_url = f"/api/share/{token}/photos/{found['photos'][0]['token']}/download"
    img = Image.open(io.BytesIO(stranger.get(photo_url).content))
    assert max(img.size) <= 2400 and img.getexif().get(0x013B) == "Tester"
    assert 0x8825 not in img.getexif()  # no GPS block

    # RAW only: the JPEG goes to the trash and strangers get the JPEG embedded in the RAW
    owner.patch(f"/api/photos/{p1['id']}", json={"decision": "keep_raw"})
    assert owner.post(f"/api/events/{event['id']}/apply", json={"trash_count": 1}).json()["trashed"] == 1
    r = stranger.get(photo_url)
    assert r.status_code == 200, r.text
    img = Image.open(io.BytesIO(r.content))
    assert max(img.size) == 480  # the stand-in RAW's embedded JPEG, not the camera JPEG


def test_a_jpeg_added_later_joins_the_photo_its_raw_registered(card, live_hub, owner, storage):
    event = owner.post("/api/events", json={"name": "Late JPEG", "date": "2026-10-03"}).json()

    # The first import happens without the JPEG on the card (it appeared only later)
    (card / "100NIKON/DSC_0001.JPG").unlink()
    status = Status()
    run_import(card, event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, status)
    assert status.errors == [] and status.phase == "done" and status.uploaded == 6
    [raw_only] = [p for p in owner.get(f"/api/events/{event['id']}/photos").json() if p["stem"] == "DSC_0001"]
    assert [f["kind"] for f in raw_only["files"]] == ["raw"]

    # The JPEG is on the card now. The re-import must not skip it as "known": it joins that photo.
    make_photo(card / "100NIKON/DSC_0001.JPG", when=T0, rating=3)
    late = do_import(card, event["id"], live_hub, storage)
    assert (late.skipped, late.uploaded) == (6, 1)
    [pair] = [p for p in owner.get(f"/api/events/{event['id']}/photos").json() if p["stem"] == "DSC_0001"]
    assert {f["kind"]: f["state"] for f in pair["files"]} == {"raw": "present", "jpeg": "present"}
    assert sorted(f.name for f in storage.list_files(event["folder"]))[0] == "DSC_0001.JPG"

    # And the same card once more: everything known, nothing to do
    assert do_import(card, event["id"], live_hub, storage).skipped == 6


def test_interrupted_upload_resumes(card, live_hub, owner, storage, monkeypatch):
    event = owner.post("/api/events", json={"name": "Flaky", "date": "2026-10-03"}).json()
    real_upload = storage.upload

    def wifi_down(*args, **kwargs):
        raise ConnectionError("wifi dropped")

    monkeypatch.setattr(storage, "upload", wifi_down)
    monkeypatch.setattr(pipeline.time, "sleep", lambda s: None)
    status = Status()
    run_import(card, event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, status)
    assert status.uploaded == 0 and len(status.errors) == 7
    assert all(
        f["state"] == "pending" for p in owner.get(f"/api/events/{event['id']}/photos").json() for f in p["files"]
    )

    monkeypatch.setattr(storage, "upload", real_upload)
    resumed = do_import(card, event["id"], live_hub, storage)
    assert (resumed.skipped, resumed.uploaded) == (6, 7)
    assert all(
        f["state"] == "present" for p in owner.get(f"/api/events/{event['id']}/photos").json() for f in p["files"]
    )


def test_a_file_stored_but_never_reported_is_not_uploaded_twice(card, live_hub, owner, storage, monkeypatch):
    event = owner.post("/api/events", json={"name": "Hub died", "date": "2026-10-03"}).json()

    def hub_unreachable(self, file_id, path):
        raise ConnectionError("hub went away after the move")

    with monkeypatch.context() as m:
        m.setattr(HubClient, "mark_uploaded", hub_unreachable)
        first = Status()
        run_import(card, event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, first)
    assert len(first.errors) == 7
    stored = sorted(f.name for f in storage.list_files(event["folder"]))

    resumed = do_import(card, event["id"], live_hub, storage)
    assert resumed.errors == []
    assert sorted(f.name for f in storage.list_files(event["folder"])) == stored
    assert all(
        f["state"] == "present" for p in owner.get(f"/api/events/{event['id']}/photos").json() for f in p["files"]
    )


def test_the_folder_picker_lists_directories_not_files(live_hub, cp_settings, tmp_path):
    from pics.config import ImporterSettings
    from pics.importer.app import create_app

    settings = ImporterSettings.model_construct(hub_url=live_hub, hub_password=OWNER_PW, nas_mount=None, port=0)
    client = TestClient(create_app(settings, cp_settings, tmp_path))
    (tmp_path / "DCIM/101NIKON").mkdir(parents=True)
    (tmp_path / "DCIM/.hidden").mkdir()
    (tmp_path / "DCIM/a file.txt").write_text("not a folder")
    r = client.get("/api/import/browse", params={"path": str(tmp_path / "DCIM")})
    assert [d["label"] for d in r.json()["dirs"]] == ["101NIKON"]
    assert r.json()["parent"] == str(tmp_path)
    assert client.get("/api/import/browse").json()["path"] == str(Path.home())  # empty: the home folder


def test_a_wrong_hub_password_is_explained_not_a_500(live_hub, cp_settings, tmp_path):
    from pics.config import ImporterSettings
    from pics.importer.app import create_app

    settings = ImporterSettings.model_construct(
        hub_url=live_hub, hub_password="not-the-password", nas_mount=None, port=0
    )
    client = TestClient(create_app(settings, cp_settings, tmp_path))
    r = client.get("/api/import/events")
    assert r.status_code == 502
    assert "rejected the password" in r.json()["detail"] and live_hub in r.json()["detail"]


def test_check_names_the_source_of_each_setting_and_never_prints_a_secret(
    live_hub, cp_settings, storage, tmp_path, monkeypatch
):
    from pics.check import run_check
    from pics.config import ImporterSettings

    (tmp_path / "x.txt").write_text("x")
    storage.upload(
        tmp_path / "x.txt", f"{cp_settings.root}/x.txt"
    )  # the test's root folder exists once it holds a file

    good = ImporterSettings.model_construct(hub_url=live_hub, hub_password=OWNER_PW, nas_mount=None, port=0)
    text = "\n".join(run_check(good, cp_settings))
    assert "accepted the password" in text and "can see /photos" in text
    assert OWNER_PW not in text and cp_settings.password not in text

    monkeypatch.setenv("IMPORTER_HUB_PASSWORD", "from-the-shell")
    bad = good.model_copy(update={"hub_password": "from-the-shell"})
    text = "\n".join(run_check(bad, cp_settings))
    assert "IMPORTER_HUB_PASSWORD, which overrides the settings file" in text
    assert "rejected the password" in text and "from-the-shell" not in text

    wrong_cp = cp_settings.model_copy(update={"password": "nope"})
    assert "can't see /photos" in "\n".join(run_check(good, wrong_cp))


def test_stop_drops_nothing_queued_and_marks_the_run_stopped(card, live_hub, storage, monkeypatch):
    import httpx

    from pics.importer.hub_client import HubClient as HC

    hub = HC(live_hub, OWNER_PW)
    client_owner = httpx.Client(base_url=live_hub, headers={"Authorization": f"Bearer {OWNER_PW}"})
    event = client_owner.post("/api/events", json={"name": "Stopped", "date": "2026-10-03"}).json()

    # stop as soon as the first pair is analysed: everything after it must be pending, not absent
    status = Status()
    original_analyze = pipeline._analyze_one
    calls = {"n": 0}

    def analyze_then_abort(*args, **kwargs):
        calls["n"] += 1
        result = original_analyze(*args, **kwargs)
        if calls["n"] == 2:
            status.aborted = True
        return result

    monkeypatch.setattr(pipeline, "_analyze_one", analyze_then_abort)
    run_import(card, event["id"], hub, storage, MODELS, status)
    assert status.phase == "stopped" and status.aborted
    # The stop is seen before the third pair, so exactly the two analysed ones are registered.
    photos = client_owner.get(f"/api/events/{event['id']}/photos").json()
    assert len(photos) == status.analyzed == 2
    states = [f["state"] for p in photos for f in p["files"]]
    assert states.count("present") == status.uploaded  # what was uploaded is what the hub knows is stored
    assert states.count("pending") == len(states) - status.uploaded > 0  # the queued rest waits, resumable later
