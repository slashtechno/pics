"""Owner exports: single files, zips, zips while uploading, the hidden mark."""

import io
import zipfile

from PIL import Image

from pics.hub.share import hidden
from tests.conftest import textured_jpeg
from tests.helpers import jpeg_bytes, register, store


def test_export_one_and_many(hub, event, storage, tmp_path):
    good = register(hub, event["id"], stem="GOOD", sha="g", kinds=("jpeg",))
    meh = register(hub, event["id"], stem="MEH", sha="m", kinds=("jpeg",))
    bad = register(hub, event["id"], stem="BAD", sha="b", kinds=("jpeg",), decision="reject")
    for pid in (good, meh, bad):
        store(hub, storage, tmp_path, event, pid)
    hub.patch(f"/api/photos/{good}", json={"rating": 5})
    hub.patch(f"/api/photos/{meh}", json={"rating": 1})

    assert hub.get(f"/api/photos/{good}/export/full").content == jpeg_bytes()  # the camera file, untouched
    small = Image.open(io.BytesIO(hub.get(f"/api/photos/{good}/export/small").content))
    assert small.size == (64, 48) and not small.getexif().get(0x8825)  # never upscaled, no GPS tag
    assert hub.get(f"/api/photos/{bad}/export/full").status_code == 404

    z = hub.get(f"/api/events/{event['id']}/export", params={"target": "full", "min_rating": 4})
    assert z.headers["content-disposition"].endswith('.zip"')
    assert zipfile.ZipFile(io.BytesIO(z.content)).namelist() == ["GOOD.jpg"]
    z = hub.get(f"/api/events/{event['id']}/export", params={"target": "small"})
    assert sorted(zipfile.ZipFile(io.BytesIO(z.content)).namelist()) == ["GOOD.jpg", "MEH.jpg"]  # BAD is rejected
    assert (
        hub.get(
            f"/api/events/{event['id']}/export", params={"target": "full", "min_rating": 5, "ids": str(meh)}
        ).status_code
        == 404
    )


def test_a_zip_survives_a_photo_that_is_still_uploading(hub, event, storage, tmp_path):
    register(hub, event["id"], stem="WAIT", sha="w", kinds=("jpeg",))  # never reported uploaded
    on_nas = register(hub, event["id"], stem="HERE", sha="h", kinds=("jpeg",))
    store(hub, storage, tmp_path, event, on_nas)
    z = hub.get(f"/api/events/{event['id']}/export", params={"target": "full"})
    assert z.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert names == ["HERE.jpg"]  # the pending one is skipped, not a truncated zip
    assert "WAIT.jpg" not in names


def export_zip(hub, event, **params) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(hub.get(f"/api/events/{event['id']}/export", params=params).content))


def test_small_export_carries_the_hidden_mark(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], stem="MARKED", sha="mk", shared=False)
    store(hub, storage, tmp_path, event, pid, jpeg=textured_jpeg())
    hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": True})
    payload = hidden.payload_for(event["id"], event["folder"])
    expected = [(payload, "event"), (hidden.payload_for(999, "elsewhere"), "other")]
    one = hub.get(f"/api/photos/{pid}/export/small").content
    assert hidden.match(one, expected) is not None  # the owner's small export carries the mark too
    assert hub.get(f"/api/photos/{pid}/export/full").content == textured_jpeg()  # full stays untouched
    z = export_zip(hub, event, target="small", ids=str(pid))
    assert hidden.match(z.read("MARKED.jpg"), expected) is not None  # zip entries carry it as well
    hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": False})
    assert hidden.match(hub.get(f"/api/photos/{pid}/export/small").content, expected) is None  # off again


def test_full_zips_carry_the_raf_but_small_ones_dont(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], stem="PAIR", sha="pf")  # jpeg + raw
    store(hub, storage, tmp_path, event, pid)
    full = export_zip(hub, event, target="full", ids=str(pid))
    assert full.namelist() == ["PAIR.jpg", "raw/PAIR.raw"], full.namelist()
    assert export_zip(hub, event, target="small", ids=str(pid)).namelist() == ["PAIR.jpg"]


def test_export_ids_accept_only_ascii_digits_and_a_bounded_count(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    url = f"/api/events/{event['id']}/export"
    assert hub.get(url, params={"target": "small", "ids": f"²,{pid}"}).status_code == 200
    assert hub.get(url, params={"target": "small", "ids": "²"}).status_code == 404
    too_many = ",".join(["1"] * 6000)
    assert hub.get(url, params={"target": "small", "ids": too_many}).status_code == 422


# --- purge loop and sweep --------------------------------------------------------------------------


def test_an_export_target_the_server_does_not_know_is_refused(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    assert hub.get(f"/api/events/{event['id']}/export", params={"target": "huge"}).status_code == 422
    assert hub.get(f"/api/photos/{pid}/export/huge").status_code == 422
    assert hub.get(f"/api/events/{event['id']}/export", params={"target": "small"}).status_code == 200
