"""`pics reanalyze`: register files added to an event's folder by hand, and measure known photos again without
losing the owner's decisions, ratings or sharing."""

import hashlib
import io
import json
from datetime import timedelta

import numpy as np
import pytest
from PIL import Image

from pics.analysis import photo as analysis_photo
from pics.hub.ingest.schemas import Analysis, FaceIn
from pics.importer.hub_client import HubClient
from pics.importer.reanalyze import reanalyze
from pics.storage import join
from tests.conftest import CARD_START, OWNER_PW, make_photo, make_raw_for, needs_exiftool, needs_face_models
from tests.conftest import FACE_MODELS as MODELS
from tests.helpers import apply_plan, do_import, files_of, ingest, jpeg_bytes, red_blue_pair, register, store

NEW = (200, 30, 30)


def analysis(**changes) -> dict:
    face = FaceIn.encode((0.1, 0.1, 0.2, 0.2), 0.9, np.zeros(512, dtype=np.float32))
    base = Analysis(preview_source="camera_jpeg", exposure="over", mean_luma=240, sharpness=7.5, dhash=5, faces=[face], numbers=["99"])
    return {**base.model_dump(mode="json"), **changes}


def put(hub, pid, meta: dict, color=NEW):
    return hub.put(
        f"/api/ingest/photos/{pid}/analysis",
        data={"meta": json.dumps(meta)},
        files={"thumb": ("t.jpg", jpeg_bytes(color)), "large": ("l.jpg", jpeg_bytes(color))},
    )


def photo_of(hub, event_id, pid) -> dict:
    return next(p for p in hub.get(f"/api/events/{event_id}/photos").json() if p["id"] == pid)


# --- the hub's side: what is replaced and what is kept ---------------------------------------------


def test_the_measurements_are_replaced_and_the_owners_choices_are_kept(hub, event, hub_settings):
    pid = register(hub, event["id"], decision="keep_both", shared=True, numbers=["7"])
    hub.patch(f"/api/photos/{pid}", json={"rating": 5})

    assert put(hub, pid, analysis()).status_code == 204

    p = photo_of(hub, event["id"], pid)
    assert (p["exposure"], p["sharpness"], p["face_count"], p["numbers"]) == ("over", 7.5, 1, ["99"])
    assert (p["decision"], p["shared"], p["rating"], p["camera_rating"]) == ("keep_both", True, 5, 2)
    assert len(p["files"]) == 2
    thumb = hub_settings.data_dir / "previews" / str(pid) / "thumb.jpg"
    assert Image.open(io.BytesIO(thumb.read_bytes())).convert("RGB").getpixel((0, 0)) == pytest.approx(NEW, abs=6)


def test_an_empty_result_clears_faces_and_numbers(hub, event):
    pid = register(hub, event["id"], numbers=["7"])
    put(hub, pid, analysis())
    assert put(hub, pid, analysis(faces=[], numbers=[])).status_code == 204
    p = photo_of(hub, event["id"], pid)
    assert (p["face_count"], p["numbers"]) == (0, [])


def test_a_bad_embedding_or_a_missing_or_deleted_photo_is_refused(hub, event, storage, tmp_path):
    pid = register(hub, event["id"])
    store(hub, storage, tmp_path, event, pid)  # a gallery with unfinished uploads can't be deleted
    bad = analysis(faces=[{"box": [0, 0, 1, 1], "score": 1, "embedding_b64": "AAAA"}])
    assert put(hub, pid, bad).status_code == 422
    assert photo_of(hub, event["id"], pid)["face_count"] == 0  # nothing was half-applied

    assert put(hub, 99999, analysis()).status_code == 404
    assert hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]}).status_code == 200
    assert put(hub, pid, analysis()).status_code == 404


def test_only_files_on_the_nas_are_offered_for_reanalysis(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg", "raw"))
    present = f"/api/ingest/events/{event['id']}/present"
    assert hub.get(present).json() == []  # registered, not uploaded yet

    paths = store(hub, storage, tmp_path, event, pid)
    assert hub.get(present).json() == [
        {
            "photo_id": pid,
            "stem": "DSC_1",
            "files": [{"kind": "jpeg", "path": paths["jpeg"]}, {"kind": "raw", "path": paths["raw"]}],
        }
    ]

    hub.patch(f"/api/photos/{pid}", json={"decision": "reject"})
    assert apply_plan(hub, event["id"]).json()["counts"]["trashed"] == 2
    assert hub.get(present).json() == []  # trashed files are not reanalysed
    assert files_of(hub, event["id"], pid)  # the rows are still there


# --- the whole path: a real import, then measuring again -------------------------------------------


@needs_exiftool
@needs_face_models
def test_reanalyze_measures_again_and_keeps_every_choice_the_owner_made(card, live_hub, owner, storage, monkeypatch):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    do_import(card, event["id"], live_hub, storage)
    before = {p["stem"] + str(i): p for i, p in enumerate(owner.get(f"/api/events/{event['id']}/photos").json())}
    group = next(p for p in before.values() if p["stem"] == "DSC_0001")
    owner.patch(f"/api/photos/{group['id']}", json={"decision": "keep_both", "shared": True, "rating": 5})

    monkeypatch.setattr(analysis_photo.numbers, "read_numbers", lambda *a, **k: ["99"])
    result = reanalyze(
        event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, everything=True, say=lambda line: None
    )

    assert (result.done, result.errors) == (6, [])
    after = {p["id"]: p for p in owner.get(f"/api/events/{event['id']}/photos").json()}
    assert set(after) == {p["id"] for p in before.values()}  # same photos, same ids
    for old in before.values():
        new = after[old["id"]]
        assert new["numbers"] == ["99"]  # replaced
        assert new["face_count"] == old["face_count"]  # same model, same faces
        assert (new["captured_at"], new["camera_rating"]) == (old["captured_at"], old["camera_rating"])
    kept = after[group["id"]]
    assert (kept["decision"], kept["shared"], kept["rating"]) == ("keep_both", True, 5)
    assert owner.get(f"/api/photos/{group['id']}/preview/thumb").status_code == 200


@needs_exiftool
@needs_face_models
def test_reanalyze_can_be_limited_to_named_photos(card, live_hub, owner, storage, monkeypatch):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    do_import(card, event["id"], live_hub, storage)
    numbers_before = {p["stem"]: p["numbers"] for p in owner.get(f"/api/events/{event['id']}/photos").json()}

    monkeypatch.setattr(analysis_photo.numbers, "read_numbers", lambda *a, **k: ["99"])
    result = reanalyze(event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, {"DSC_0004"}, say=lambda line: None)

    assert result.done == 1
    now = {p["stem"]: p["numbers"] for p in owner.get(f"/api/events/{event['id']}/photos").json()}
    assert now["DSC_0004"] == ["99"]
    assert {k: v for k, v in now.items() if k != "DSC_0004"} == {
        k: v for k, v in numbers_before.items() if k != "DSC_0004"
    }


@needs_exiftool
@needs_face_models
def test_a_raw_only_photo_is_measured_from_its_embedded_jpeg(live_hub, owner, storage, tmp_path):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    jpeg = make_photo(tmp_path / "card" / "DSC_0001.JPG", when=CARD_START + timedelta(seconds=1), color=(20, 120, 60))
    raw = make_raw_for(jpeg)
    jpeg.unlink(missing_ok=True)
    assert raw.exists()
    do_import(tmp_path / "card", event["id"], live_hub, storage)

    result = reanalyze(
        event["id"], HubClient(live_hub, OWNER_PW), storage, MODELS, everything=True, say=lambda line: None
    )

    assert (result.done, result.errors) == (1, [])


# --- files added by hand: no mount, no upload ------------------------------------------------------


def hub_client(live_hub) -> HubClient:
    return HubClient(live_hub, OWNER_PW)


def drop_by_hand(storage, event, tmp_path):
    """A RAW+JPEG pair in the event's folder and one JPEG in a subfolder, put there the way copyparty's uploader would."""
    pair = make_photo(tmp_path / "late" / "DSC_0099.JPG", color=(10, 200, 10), when=CARD_START + timedelta(minutes=5))
    raw = make_raw_for(pair)
    extra = make_photo(tmp_path / "late" / "DSC_0100.JPG", color=(200, 10, 200), when=CARD_START + timedelta(minutes=6))
    return {
        storage.relative(storage.upload(pair, join(storage.at(event["folder"]), "DSC_0099.JPG")).path),
        storage.relative(storage.upload(raw, join(storage.at(event["folder"]), "DSC_0099.NEF")).path),
        storage.relative(storage.upload(extra, join(storage.at(event["folder"]), "extra", "DSC_0100.JPG")).path),
    }


@needs_exiftool
@needs_face_models
def test_new_files_are_registered_in_place_and_known_photos_are_left_alone(
    card, live_hub, owner, storage, tmp_path, monkeypatch
):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    do_import(card, event["id"], live_hub, storage)
    before = {p["id"]: p for p in owner.get(f"/api/events/{event['id']}/photos").json()}
    by_hand = drop_by_hand(storage, event, tmp_path)

    monkeypatch.setattr(analysis_photo.numbers, "read_numbers", lambda *a, **k: ["99"])
    result = reanalyze(event["id"], hub_client(live_hub), storage, MODELS, say=lambda line: None)

    assert (result.registered, result.done, result.errors) == (2, 0, [])  # a RAW+JPEG pair is one photo
    after = {p["id"]: p for p in owner.get(f"/api/events/{event['id']}/photos").json()}
    assert len(after) == len(before) + 2
    assert all(after[i]["numbers"] == before[i]["numbers"] for i in before)  # the default measures only what's new
    assert sorted(p["numbers"] == ["99"] for i, p in after.items() if i not in before) == [True, True]
    stored = {f["path"] for p in owner.get(f"/api/ingest/events/{event['id']}/present").json() for f in p["files"]}
    assert by_hand <= stored
    assert [f.name for f in storage.list_files(storage.at(event["folder"]))].count(
        "DSC_0099.JPG"
    ) == 1  # nothing was uploaded again

    again = reanalyze(event["id"], hub_client(live_hub), storage, MODELS, say=lambda line: None)
    assert (again.registered, again.done) == (0, 0)


@needs_exiftool
@needs_face_models
def test_all_measures_known_photos_once_and_new_ones_are_not_measured_twice(card, live_hub, owner, storage, tmp_path):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    do_import(card, event["id"], live_hub, storage)
    drop_by_hand(storage, event, tmp_path)

    result = reanalyze(event["id"], hub_client(live_hub), storage, MODELS, everything=True, say=lambda line: None)

    assert (result.registered, result.done, result.errors) == (2, 6, [])


@needs_exiftool
@needs_face_models
def test_a_copy_of_an_imported_photo_is_reported_not_registered_again(card, live_hub, owner, storage, tmp_path):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    do_import(card, event["id"], live_hub, storage)
    known = len(owner.get(f"/api/events/{event['id']}/photos").json())
    copy = tmp_path / "copy.JPG"
    copy.write_bytes((card / "100NIKON" / "DSC_0002.JPG").read_bytes())
    path = storage.relative(storage.upload(copy, join(storage.at(event["folder"]), "copy-of-0002.JPG")).path)
    broken = tmp_path / "broken.JPG"
    broken.write_bytes(b"not a picture")
    storage.upload(broken, join(storage.at(event["folder"]), "broken.JPG"))

    result = reanalyze(event["id"], hub_client(live_hub), storage, MODELS, say=lambda line: None)

    # The broken file is new, so it is an error: calling it a copy would invite deleting the only one
    assert (result.registered, result.unregistered) == (0, [path])
    assert len(result.errors) == 1 and result.errors[0].startswith("broken:")
    assert len(owner.get(f"/api/events/{event['id']}/photos").json()) == known


@needs_exiftool
def test_a_raw_beside_a_copied_jpeg_joins_its_photo(live_hub, owner, storage, tmp_path):
    """Both JPEGs are new to the hub, so the second is refused as a copy only when it is registered. Its RAW is not a
    copy: calling it one would invite deleting the only one."""
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    jpeg, raw = red_blue_pair(tmp_path)
    for source, name in ((jpeg, "x/A.JPG"), (jpeg, "y/A.JPG"), (raw, "y/A.NEF")):
        storage.upload(source, join(storage.at(event["folder"]), name))

    result = reanalyze(event["id"], hub_client(live_hub), storage, MODELS, say=lambda line: None)

    assert (result.registered, result.errors) == (1, [])
    assert [path.split("/", 1)[1] for path in result.unregistered] == ["y/A.JPG"]
    assert sorted((f["kind"], f["state"]) for f in files_of(owner, event["id"])) == [("jpeg", "present"), ("raw", "present")]


@needs_exiftool
def test_a_file_the_hub_thinks_is_still_uploading_but_is_already_stored_is_marked_uploaded(live_hub, owner, storage, tmp_path):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    data = jpeg_bytes()
    sha = {"jpeg": hashlib.sha256(data).hexdigest()}
    assert ingest(owner, event["id"], stem="DSC_7", kinds=("jpeg",), sha256s=sha).status_code == 200
    assert [f["state"] for f in files_of(owner, event["id"])] == ["pending"]
    local = tmp_path / "DSC_7.jpeg"
    local.write_bytes(data)
    path = storage.relative(
        storage.upload(local, join(storage.at(event["folder"]), "DSC_7.jpeg")).path
    )  # it landed, but the report never did

    result = reanalyze(event["id"], hub_client(live_hub), storage, MODELS, say=lambda line: None)

    assert (result.registered, result.errors) == (0, [])
    assert [f["state"] for f in files_of(owner, event["id"])] == ["present"]
    assert owner.get(f"/api/ingest/events/{event['id']}/present").json()[0]["files"][0]["path"] == path


@needs_exiftool
def test_a_stem_that_names_no_photo_is_reported(live_hub, owner, storage):
    event = owner.post("/api/events", json={"name": "Game", "date": "2026-10-03"}).json()
    result = reanalyze(event["id"], hub_client(live_hub), storage, MODELS, {"NOPE_0001"}, say=lambda line: None)
    assert (result.registered, result.done, result.unknown_stems) == (0, 0, ["NOPE_0001"])
