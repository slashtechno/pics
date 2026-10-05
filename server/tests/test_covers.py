"""Event covers: always a photo guests may see, and nothing shared means no cover and no listing."""



from tests.helpers import register, store, thumb_color


def _is_red(color):
    return color[0] > color[1] + 40


def test_the_cover_is_a_photo_guests_may_see(hub, anon, event, storage, tmp_path):
    """One rule, one picture, the same for the dashboard and for the home page: the photo the owner
    picked if guests may see it, else the event's newest one they may see."""
    first = register(hub, event["id"], stem="FIRST", sha="cover1", shared=True, preview=(220, 30, 30))
    second = register(hub, event["id"], stem="SECOND", sha="cover2", shared=True, preview=(30, 220, 30))
    newest = register(hub, event["id"], stem="NEWEST", sha="cover3", preview=(30, 30, 220))
    for pid in (first, second, newest):
        store(hub, storage, tmp_path, event, pid)
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "discoverable"}).json()["address"]

    def cover_color():
        token = anon.get("/api/discoverable").json()[0]["cover"]
        return thumb_color(anon, address, token)

    # the newest photo isn't shared, so it isn't the cover: the newest one a guest may see is
    out = hub.get(f"/api/events/{event['id']}").json()
    assert out["cover_photo_id"] is None and out["cover"] == second
    assert not _is_red(cover_color())
    refused = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": newest})
    assert refused.status_code == 422 and "share it first" in refused.json()["detail"]

    # picked: that photo, on the dashboard card and on the home page alike
    out = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first}).json()
    assert out["cover_photo_id"] == first and out["cover"] == first
    assert _is_red(cover_color())

    # unsharing it — or rejecting it, singly or in bulk — hands the choice back to the event
    hub.patch(f"/api/photos/{first}", json={"shared": False})
    assert hub.get(f"/api/events/{event['id']}").json()["cover_photo_id"] is None
    assert not _is_red(cover_color())
    hub.patch(f"/api/photos/{first}", json={"shared": True})
    hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first})
    hub.patch(f"/api/photos/{first}", json={"decision": "reject"})
    assert hub.get(f"/api/events/{event['id']}").json()["cover_photo_id"] is None
    hub.patch(f"/api/photos/{first}", json={"decision": "keep_both", "shared": True})
    hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first})
    hub.post("/api/photos/bulk", json={"photo_ids": [first], "shared": False})
    assert hub.get(f"/api/events/{event['id']}").json()["cover_photo_id"] is None

    # and explicitly: back to the event's own choice
    hub.patch(f"/api/photos/{first}", json={"shared": True})
    hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": first})
    out = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": 0}).json()
    assert out["cover_photo_id"] is None and out["cover"] == second


def test_an_event_with_nothing_to_show_is_not_listed(hub, anon, event, storage, tmp_path):
    """Nothing shared is nothing to show: no cover, and no entry on the home page — a stranger would
    land on an empty event. It appears the moment a photo is shared, and goes again if that photo is
    rejected."""
    pid = register(hub, event["id"], stem="ALONE", sha="alone", shared=False)
    store(hub, storage, tmp_path, event, pid)
    out = hub.patch(f"/api/events/{event['id']}", json={"visibility": "discoverable"}).json()
    assert out["cover"] is None and out["cover_photo_id"] is None
    assert anon.get("/api/discoverable").json() == []

    hub.patch(f"/api/photos/{pid}", json={"shared": True, "decision": "keep_both"})
    listed = anon.get("/api/discoverable").json()
    assert [d["address"] for d in listed] == [out["address"]] and listed[0]["photos"] == 1
    assert listed[0]["cover"] and hub.get(f"/api/events/{event['id']}").json()["cover"] == pid

    hub.patch(f"/api/photos/{pid}", json={"decision": "reject"})
    assert anon.get("/api/discoverable").json() == []


def test_a_cover_has_to_be_a_photo_of_its_own_event(hub, anon, event):
    """The pick is scoped to the event: another event's photo, or one that doesn't exist, is refused."""
    mine = register(hub, event["id"], stem="MINE", sha="mine-cover", shared=True)
    other = hub.post("/api/events", json={"name": "Other", "date": "2026-10-03"}).json()
    theirs = register(hub, other["id"], stem="THEIRS", sha="theirs-cover", shared=True)

    refused = hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": theirs})
    assert refused.status_code == 422 and "isn't in this event" in refused.json()["detail"]
    assert hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": 99999}).status_code == 422
    assert hub.patch(f"/api/events/{event['id']}", json={"cover_photo_id": mine}).status_code == 200
    assert hub.get(f"/api/events/{event['id']}").json()["cover"] == mine
