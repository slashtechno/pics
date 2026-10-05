"""Photo decisions: a keep needs the file it keeps."""


from tests.helpers import flag_event, register, store


def test_a_keep_needs_the_file_it_keeps(hub, event):
    raw_only = register(hub, event["id"], stem="R", sha="r", kinds=("raw",))
    jpeg_only = register(hub, event["id"], stem="J", sha="j", kinds=("jpeg",))
    assert hub.patch(f"/api/photos/{jpeg_only}", json={"decision": "keep_raw"}).status_code == 400
    pid = raw_only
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
    assert hub.get(f"/api/photos/{pid}/export/small").status_code == 404
