"""Photo decisions: a keep needs the file it keeps."""

import io
import subprocess

from PIL import Image

from tests.conftest import make_photo, make_raw_for, needs_exiftool
from tests.helpers import flag_event, jpeg_bytes, register, store


def test_a_keep_needs_the_file_it_keeps(hub, event):
    pid = register(hub, event["id"], stem="R", sha="r", kinds=("raw",))
    jpeg_only = register(hub, event["id"], stem="J", sha="j", kinds=("jpeg",))
    assert hub.patch(f"/api/photos/{jpeg_only}", json={"decision": "keep_raw"}).status_code == 400
    assert hub.patch(f"/api/photos/{pid}", json={"decision": "keep_jpeg"}).status_code == 400
    assert hub.post("/api/photos/bulk", json={"photo_ids": [pid], "decision": "keep_jpeg"}).json()["skipped"] == 1
    assert {p["decision"] for p in hub.get(f"/api/events/{event['id']}/photos").json()} == {"undecided"}


def test_photos_of_a_deleted_gallery_cannot_be_edited_but_can_be_read(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    other = hub.post("/api/events", json={"name": "Live", "date": "2026-10-04"}).json()
    live = register(hub, other["id"], stem="LIVE", sha="live", kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})

    r = hub.patch(f"/api/photos/{pid}", json={"rating": 5})
    assert r.status_code == 404 and r.json()["detail"] == "No such photo"
    r = hub.post("/api/photos/bulk", json={"photo_ids": [live, pid], "decision": "reject"})
    assert r.status_code == 404 and r.json()["detail"] == "No such photo"
    assert hub.get(f"/api/events/{other['id']}/photos").json()[0]["decision"] == "undecided"  # nothing applied
    assert hub.get(f"/api/photos/{pid}/preview/thumb").status_code == 200  # reads are unchanged


def test_photos_of_a_canary_event_cannot_be_edited(hub, event, hub_settings):
    pid = register(hub, event["id"], kinds=("jpeg",))
    flag_event(hub_settings, event["id"], is_canary=True)
    assert hub.patch(f"/api/photos/{pid}", json={"rating": 5}).status_code == 404
    assert hub.post("/api/photos/bulk", json={"photo_ids": [pid], "shared": True}).status_code == 404
    assert hub.get(f"/api/events/{event['id']}/export").status_code == 404


def test_zooming_gives_the_camera_jpeg_as_stored(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], kinds=("jpeg",))
    store(hub, storage, tmp_path, event, pid)
    r = hub.get(f"/api/photos/{pid}/full")
    assert r.content == jpeg_bytes() and r.headers["content-type"] == "image/jpeg"


@needs_exiftool
def test_zooming_a_raw_only_photo_gives_its_embedded_jpeg_with_the_raws_orientation(hub, event, storage, tmp_path):
    camera = make_photo(tmp_path / "CAM.jpg")
    subprocess.run(["exiftool", "-q", "-overwrite_original", "-Orientation#=6", str(camera)], check=True)
    pid = register(hub, event["id"], stem="CAM", sha="raw-only", kinds=("raw",))
    store(hub, storage, tmp_path, event, pid, jpeg=make_raw_for(camera).read_bytes())

    r = hub.get(f"/api/photos/{pid}/full")
    assert r.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(r.content)).getexif()[0x0112] == 6  # the embedded JPEG carries none of its own
    assert hub.get(f"/api/photos/{pid}/original/jpeg").status_code == 404  # the stored-file route stays honest


def test_zooming_a_photo_with_nothing_on_the_nas_is_a_404(hub, event):
    pid = register(hub, event["id"], kinds=("jpeg",))
    assert hub.get(f"/api/photos/{pid}/full").status_code == 404
