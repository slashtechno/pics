"""Owner exports: the file choice, how the JPEG is treated, bare files vs zips, uploads still in flight."""

import io
import subprocess
import zipfile

from PIL import Image, ImageChops

from pics.hub.share import hidden
from pics.storage import join
from tests.conftest import make_photo, make_raw_for, needs_exiftool, textured_jpeg
from tests.helpers import files_of, jpeg_bytes, register, store


def export(hub, event, **params):
    return hub.get(f"/api/events/{event['id']}/export", params=params)


def export_zip(hub, event, **params) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(export(hub, event, **params).content))


def test_the_jpeg_is_the_camera_file_until_you_ask_for_more(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    plain = export(hub, event, ids=str(pid))
    assert plain.content == jpeg_bytes()  # the stored bytes, not a copy drawn again
    assert plain.headers["content-type"] == "image/jpeg"
    reduced = export(hub, event, ids=str(pid), reduce=True)
    assert reduced.content != jpeg_bytes()
    drawn = Image.open(io.BytesIO(reduced.content))
    assert drawn.size == (64, 48) and not drawn.getexif().get(0x8825)  # never upscaled, no GPS tag


def test_one_file_comes_bare_and_several_come_zipped(hub, event, storage, tmp_path):
    good = register(hub, event["id"], stem="GOOD", sha="g", kinds=("jpeg",))
    meh = register(hub, event["id"], stem="MEH", sha="m", kinds=("jpeg",))
    bad = register(hub, event["id"], stem="BAD", sha="b", kinds=("jpeg",), decision="reject")
    for pid in (good, meh, bad):
        store(hub, storage, tmp_path, event, pid)
    hub.patch(f"/api/photos/{good}", json={"rating": 5})
    hub.patch(f"/api/photos/{meh}", json={"rating": 1})

    one = export(hub, event, min_rating=4)
    assert one.headers["content-disposition"] == 'attachment; filename="GOOD.jpg"'
    both = export_zip(hub, event)
    assert sorted(both.namelist()) == ["GOOD.jpg", "MEH.jpg"]  # BAD is rejected
    assert export(hub, event).headers["content-disposition"].endswith('.zip"')
    assert export(hub, event, ids=str(bad)).status_code == 404
    assert export(hub, event, min_rating=5, ids=str(meh)).status_code == 404


def test_an_unrated_photo_counts_as_three_stars_when_filtering(hub, event, storage, tmp_path):
    unrated = register(hub, event["id"], stem="NONE", sha="n", kinds=("jpeg",))
    low = register(hub, event["id"], stem="LOW", sha="l", kinds=("jpeg",))
    for pid in (unrated, low):
        store(hub, storage, tmp_path, event, pid)
    hub.patch(f"/api/photos/{unrated}", json={"rating": 0})
    hub.patch(f"/api/photos/{low}", json={"rating": 2})

    assert export(hub, event, min_rating=3).headers["content-disposition"] == 'attachment; filename="NONE.jpg"'
    assert export(hub, event, min_rating=4).status_code == 404


def test_a_zip_survives_a_photo_that_is_still_uploading(hub, event, storage, tmp_path):
    register(hub, event["id"], stem="WAIT", sha="w", kinds=("jpeg",))  # never reported uploaded
    on_nas = register(hub, event["id"], stem="HERE", sha="h", kinds=("jpeg",))
    store(hub, storage, tmp_path, event, on_nas)
    r = export(hub, event)
    assert r.status_code == 200
    assert r.headers["content-disposition"] == 'attachment; filename="HERE.jpg"'  # the pending one is skipped


def test_the_raw_is_the_stored_file_and_you_can_take_it_with_the_jpeg(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], stem="PAIR", sha="pf")  # jpeg + raw
    store(hub, storage, tmp_path, event, pid)
    assert export_zip(hub, event, ids=str(pid), raw=True).namelist() == ["PAIR.jpg", "raw/PAIR.raw"]
    only_raw = export(hub, event, ids=str(pid), raw=True, jpeg=False)
    assert only_raw.content == jpeg_bytes() and only_raw.headers["content-type"] == "application/octet-stream"
    assert only_raw.headers["content-disposition"] == 'attachment; filename="PAIR.raw"'


def test_a_raw_you_asked_for_that_a_photo_does_not_have_is_skipped(hub, event, storage, tmp_path):
    jpeg_only = register(hub, event["id"], stem="J", sha="j", kinds=("jpeg",))
    store(hub, storage, tmp_path, event, jpeg_only)
    assert export(hub, event, raw=True, jpeg=False).status_code == 404
    assert export(hub, event, raw=False, jpeg=False).status_code == 422


def test_the_hidden_mark_is_the_exports_choice_not_the_events(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], stem="MARKED", sha="mk", shared=False)
    store(hub, storage, tmp_path, event, pid, jpeg=textured_jpeg())
    expected = [(hidden.payload_for("Tester"), "event"), (hidden.payload_for("Someone Else"), "other")]
    hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": False})
    assert hidden.match(export(hub, event, ids=str(pid), hidden_mark=True).content, expected) is not None
    one_in_zip = export_zip(hub, event, ids=str(pid), raw=True, hidden_mark=True)
    assert hidden.match(one_in_zip.read("MARKED.jpg"), expected) is not None
    hub.patch(f"/api/events/{event['id']}", json={"hidden_mark": True})
    assert hidden.match(export(hub, event, ids=str(pid)).content, expected) is None  # the event's setting alone marks nothing


def test_the_watermark_is_the_exports_choice_not_the_events(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid, jpeg=textured_jpeg())
    hub.patch(f"/api/events/{event['id']}", json={"watermark": False})

    def drawn(**options) -> Image.Image:
        return Image.open(io.BytesIO(export(hub, event, ids=str(pid), reduce=True, **options).content)).convert("RGB")

    plain, stamped = drawn(), drawn(watermark=True)
    w, h = plain.size
    changed = ImageChops.difference(plain, stamped)
    assert changed.crop((0, 0, w // 2, h // 2)).getbbox() is None  # only the bottom-right corner is stamped
    assert changed.crop((w // 2, h // 2, w, h)).getbbox() is not None


def test_files_that_share_a_name_are_told_apart_by_the_photos_id(hub, event, storage, tmp_path):
    ids = [register(hub, event["id"], stem="DSC_1", sha=f"dup{i}") for i in range(2)]
    for pid in ids:
        store(hub, storage, tmp_path, event, pid)
    names = export_zip(hub, event, raw=True).namelist()
    assert len(names) == len(set(names)) == 4


def test_export_ids_accept_only_ascii_digits_and_a_bounded_count(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    assert export(hub, event, ids=f"²,{pid}").status_code == 200
    assert export(hub, event, ids="²").status_code == 422  # no valid id is not "everything"
    assert export(hub, event, ids="").status_code == 422
    assert export(hub, event, ids=",".join(["1"] * 6000)).status_code == 422


@needs_exiftool
def test_a_photo_kept_as_raw_only_exports_its_embedded_jpeg_upright_and_with_its_camera_tags(
    hub, event, storage, tmp_path
):
    """Cameras embed that JPEG with no EXIF at all: left alone it opens sideways with no date or camera."""
    camera = make_photo(tmp_path / "CAM.jpg", serial="77")
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-Orientation#=6", str(camera)], check=True)
    raw = make_raw_for(camera)
    pid = register(hub, event["id"], stem="CAM", sha="raw-only", kinds=("raw",))
    store(hub, storage, tmp_path, event, pid, jpeg=raw.read_bytes())

    exif = Image.open(io.BytesIO(export(hub, event, ids=str(pid)).content)).getexif()
    assert (exif[0x0112], exif[0x0110]) == (6, "TEST CAM")  # orientation, model
    assert exif.get_ifd(0x8769)[0xA431] == "77"  # the serial number, in the Exif sub-block
    upright = Image.open(io.BytesIO(export(hub, event, ids=str(pid), reduce=True).content))
    assert upright.size == (320, 480)  # drawn again, so the rotation is applied to the pixels


@needs_exiftool
def test_a_pair_whose_jpeg_was_trashed_exports_the_raws_embedded_jpeg(hub, event, storage, tmp_path):
    """Where a file sits (photos volume or trash) decides what is exported, not which rows exist."""
    camera = make_photo(tmp_path / "CAM.jpg", color=(200, 30, 30), size=(1600, 1067))
    raw = make_raw_for(make_photo(tmp_path / "other" / "CAM.jpg", color=(30, 30, 200), size=(1600, 1067)))
    pid = register(hub, event["id"], stem="CAM", kinds=("jpeg", "raw"), decision="keep_raw")
    for f in files_of(hub, event["id"], pid):
        path = storage.relative(
            storage.upload(camera if f["kind"] == "jpeg" else raw, join(storage.at(event["folder"]), f["name"])).path
        )
        assert hub.post(f"/api/ingest/files/{f['id']}/uploaded", json={"path": path}).status_code == 204

    assert Image.open(io.BytesIO(export(hub, event, ids=str(pid)).content)).size == (1600, 1067)  # the camera JPEG
    plan = hub.get(f"/api/events/{event['id']}/plan").json()
    body = {"trash_count": plan["trash_count"], "restore_count": plan["restore_count"]}
    assert hub.post(f"/api/events/{event['id']}/apply", json=body).status_code == 200

    exported = Image.open(io.BytesIO(export(hub, event, ids=str(pid)).content))
    assert exported.size == (480, 320) and exported.getpixel((240, 160))[2] > 150  # the RAW's embedded JPEG
