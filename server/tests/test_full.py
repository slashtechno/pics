"""`/full`: the picture at full size for zooming to 100%, from the same file the previews are cut from."""

import io

from PIL import Image

from tests.conftest import needs_exiftool
from tests.helpers import apply_plan, red_blue_pair, register, store, store_red_blue_pair


def pixels(r):
    img = Image.open(io.BytesIO(r.content))
    return img.size, img.getpixel((img.width // 2, img.height // 2))


@needs_exiftool
def test_a_pair_zooms_into_the_camera_jpeg(hub, event, storage, tmp_path):
    pid = store_red_blue_pair(hub, storage, tmp_path, event)
    r = hub.get(f"/api/photos/{pid}/full")
    size, centre = pixels(r)
    assert size == (1600, 1067) and centre[0] > 150
    assert r.headers["x-picture-source"] == "camera_jpeg"


@needs_exiftool
def test_a_raw_only_photo_zooms_into_its_embedded_jpeg(hub, event, storage, tmp_path):
    _, raw = red_blue_pair(tmp_path)
    pid = register(hub, event["id"], stem="R", kinds=("raw",))
    store(hub, storage, tmp_path, event, pid, raw=raw.read_bytes())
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
def test_cutting_the_previews_again_changes_the_revision(hub, event, storage, tmp_path):
    store_red_blue_pair(hub, storage, tmp_path, event, decision="keep_raw")
    revs = lambda: hub.get(f"/api/events/{event['id']}/photos").json()[0]["preview_rev"]  # noqa: E731
    before = revs()
    assert apply_plan(hub, event["id"]).status_code == 200
    assert revs() != before
