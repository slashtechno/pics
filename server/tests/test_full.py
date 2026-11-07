"""`/full`: the picture at full size for zooming to 100%, from the same file the previews are cut from."""

import io

from PIL import Image

from pics.storage import join
from tests.conftest import make_photo, make_raw_for, needs_exiftool
from tests.helpers import files_of, register


def put(hub, storage, event, pid, **sources):
    for f in files_of(hub, event["id"], pid):
        path = storage.relative(storage.upload(sources[f["kind"]], join(storage.at(event["folder"]), f["name"])).path)
        assert hub.post(f"/api/ingest/files/{f['id']}/uploaded", json={"path": path}).status_code == 204


def pixels(r):
    img = Image.open(io.BytesIO(r.content))
    return img.size, img.getpixel((img.width // 2, img.height // 2))


@needs_exiftool
def test_a_pair_zooms_into_the_camera_jpeg(hub, event, storage, tmp_path):
    camera = make_photo(tmp_path / "CAM.jpg", color=(200, 30, 30), size=(1600, 1067))
    raw = make_raw_for(make_photo(tmp_path / "other" / "CAM.jpg", color=(30, 30, 200), size=(1600, 1067)))
    pid = register(hub, event["id"], stem="CAM", kinds=("jpeg", "raw"))
    put(hub, storage, event, pid, jpeg=camera, raw=raw)
    r = hub.get(f"/api/photos/{pid}/full")
    size, centre = pixels(r)
    assert size == (1600, 1067) and centre[0] > 150
    assert r.headers["x-picture-source"] == "camera_jpeg"


@needs_exiftool
def test_a_raw_only_photo_zooms_into_its_embedded_jpeg(hub, event, storage, tmp_path):
    raw = make_raw_for(make_photo(tmp_path / "other" / "R.jpg", color=(30, 30, 200), size=(1600, 1067)))
    pid = register(hub, event["id"], stem="R", kinds=("raw",))
    put(hub, storage, event, pid, raw=raw)
    r = hub.get(f"/api/photos/{pid}/full")
    assert pixels(r)[1][2] > 150 and r.headers["x-picture-source"] == "raw_embedded"
    assert hub.get(f"/api/events/{event['id']}/photos").json()[0]["preview_source"] == "raw_embedded"


def test_a_photo_with_nothing_on_the_nas_has_no_full_size(hub, event):
    pid = register(hub, event["id"], kinds=("jpeg",))
    assert hub.get(f"/api/photos/{pid}/full").status_code == 404


def test_a_url_with_the_current_revision_is_cached_for_good_and_any_other_is_checked(hub, event):
    pid = register(hub, event["id"], kinds=("jpeg",))
    rev = hub.get(f"/api/events/{event['id']}/photos").json()[0]["preview_rev"]
    url = f"/api/photos/{pid}/preview/large"
    assert "immutable" in hub.get(f"{url}?v={rev}").headers["cache-control"]
    assert hub.get(f"{url}?v=old").headers["cache-control"] == "private, no-cache"
    assert hub.get(url).headers["cache-control"] == "private, no-cache"


@needs_exiftool
def test_cutting_the_previews_again_changes_the_revision(hub, event, storage, tmp_path, hub_settings):
    camera = make_photo(tmp_path / "CAM.jpg", color=(200, 30, 30), size=(1600, 1067))
    raw = make_raw_for(make_photo(tmp_path / "other" / "CAM.jpg", color=(30, 30, 200), size=(1600, 1067)))
    pid = register(hub, event["id"], stem="CAM", kinds=("jpeg", "raw"), decision="keep_raw")
    put(hub, storage, event, pid, jpeg=camera, raw=raw)
    revs = lambda: hub.get(f"/api/events/{event['id']}/photos").json()[0]["preview_rev"]  # noqa: E731
    before = revs()
    plan = hub.get(f"/api/events/{event['id']}/plan").json()
    body = {"trash_count": plan["trash_count"], "restore_count": plan["restore_count"]}
    assert hub.post(f"/api/events/{event['id']}/apply", json=body).status_code == 200
    assert revs() != before
