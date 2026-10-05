"""Photo decisions: a keep needs the file it keeps."""



from tests.helpers import register


def test_a_keep_needs_the_file_it_keeps(hub, event):
    raw_only = register(hub, event["id"], stem="R", sha="r", kinds=("raw",))
    jpeg_only = register(hub, event["id"], stem="J", sha="j", kinds=("jpeg",))
    assert hub.patch(f"/api/photos/{jpeg_only}", json={"decision": "keep_raw"}).status_code == 400
    pid = raw_only
    assert hub.patch(f"/api/photos/{pid}", json={"decision": "keep_jpeg"}).status_code == 400
    assert hub.post("/api/photos/bulk", json={"photo_ids": [pid], "decision": "keep_jpeg"}).json()["skipped"] == 1
    assert {p["decision"] for p in hub.get(f"/api/events/{event['id']}/photos").json()} == {"undecided"}
