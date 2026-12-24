"""What a guest may see: the visibility law, shared-only search, the gallery, and the order guests get."""

import io

from PIL import Image, ImageChops

from tests.conftest import textured_jpeg
from tests.helpers import register, share_photo, store, thumb_color


def test_share_is_private_until_published(hub, anon, event):
    token = event["address"]
    assert anon.get(f"/api/share/{token}").status_code == 404
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    assert anon.get(f"/api/share/{token}").json()["photo_count"] == 0
    register(hub, event["id"])
    assert anon.get(f"/api/share/{token}").json()["photo_count"] == 0  # imported is not shared


def test_only_explicitly_shared_photos_are_findable(hub, anon, event):
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    register(hub, event["id"], stem="A", sha="a", numbers=["23"], shared=True)
    register(hub, event["id"], stem="B", sha="b", numbers=["23"])  # kept, but never shared
    rejected = register(hub, event["id"], stem="C", sha="c", numbers=["23"], shared=True)
    hub.patch(f"/api/photos/{rejected}", json={"decision": "reject"})  # rejecting unshares
    assert hub.patch(f"/api/photos/{rejected}", json={"shared": True}).status_code == 400
    token = event["address"]
    found = anon.get(f"/api/share/{token}/search/number/23").json()["photos"]
    assert len(found) == 1
    view = anon.get(f"/api/share/{token}/photos/{found[0]['token']}/view")
    assert view.status_code == 200 and view.headers["content-type"] == "image/jpeg"

    other = hub.post("/api/events", json={"name": "Other", "date": "2026-10-04"}).json()
    hub.patch(f"/api/events/{other['id']}", json={"visibility": "link"})
    other_token = other["address"]
    assert anon.get(f"/api/share/{other_token}/photos/{found[0]['token']}/view").status_code == 404
    assert anon.get(f"/api/share/{token}/photos/1/view").status_code == 404  # raw ids don't work


def test_gallery_lists_only_shared_photos_and_only_when_on(hub, anon, event):
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"})
    register(hub, event["id"], stem="A", sha="a", shared=True)
    register(hub, event["id"], stem="B", sha="b")
    token = event["address"]
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404
    hub.patch(f"/api/events/{event['id']}", json={"gallery": True})
    listed = anon.get(f"/api/share/{token}/gallery").json()["photos"]
    assert len(listed) == 1
    owned = hub.get(f"/api/events/{event['id']}/photos").json()[0]
    assert (listed[0]["id"], listed[0]["stem"]) == (owned["id"], owned["stem"])  # what a permalink and the viewer name


def test_downloads_are_reduced_unless_turned_off(hub, anon, event, storage, tmp_path):
    original = (3200, 2133)  # past the 2400 px long edge a reduced copy gets
    pid = register(hub, event["id"], kinds=("jpeg",), shared=True)
    store(hub, storage, tmp_path, event, pid, jpeg=textured_jpeg(*original))
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True}).json()["address"]
    token = anon.get(f"/api/share/{address}/gallery").json()["photos"][0]["token"]

    def download() -> Image.Image:
        r = anon.get(f"/api/share/{address}/photos/{token}/download")
        assert r.status_code == 200, r.text
        return Image.open(io.BytesIO(r.content)).convert("RGB")

    assert event["reduce_downloads"] is True  # on by default, so it can't be forgotten
    marked = download()
    assert max(marked.size) == 2400

    # The same copy without the watermark differs only where the mark is stamped: the bottom-right corner
    hub.patch(f"/api/events/{event['id']}", json={"watermark": False})
    plain = download()
    assert plain.size == marked.size
    w, h = marked.size
    changed = ImageChops.difference(marked, plain)
    assert changed.crop((0, 0, w // 2, h // 2)).getbbox() is None
    assert changed.crop((w // 2, h // 2, w, h)).getbbox() is not None

    hub.patch(f"/api/events/{event['id']}", json={"reduce_downloads": False})
    assert download().size == original


def test_visibility_law_private_link_discoverable(hub, anon, event, storage, tmp_path):
    """The whole access model, state by state: one address, plus every address it used to have; only
    the home page listing cares about `discoverable`."""
    token = event["address"]
    pid = register(hub, event["id"], stem="ST", sha="st", shared=True)
    store(hub, storage, tmp_path, event, pid, jpeg=textured_jpeg())

    # private: even a valid address and a shared photo show nothing
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "private"})
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404

    # link: the address works, whatever it is now
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True})
    assert len(anon.get(f"/api/share/{token}/gallery").json()["photos"]) == 1
    hub.patch(f"/api/events/{event['id']}", json={"address": "championship-2026"})
    assert len(anon.get("/api/share/championship-2026/gallery").json()["photos"]) == 1
    assert anon.get(f"/api/share/{token}/gallery").status_code == 200  # renamed: the old one is an alias
    assert anon.get("/api/discoverable").json() == []  # link-only is not listed

    # discoverable: the same address, plus the home page listing
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "discoverable"})
    listed = anon.get("/api/discoverable").json()
    assert [d["address"] for d in listed] == ["championship-2026"] and listed[0]["photos"] == 1
    assert listed[0]["cover"]

    # renaming again keeps both earlier addresses reachable, and an alias can be dropped
    hub.patch(f"/api/events/{event['id']}", json={"address": "state-finals"})
    for address in ("state-finals", "championship-2026", token):
        assert anon.get(f"/api/share/{address}/gallery").status_code == 200
    hub.patch(f"/api/events/{event['id']}", json={"aliases": "championship-2026"})  # drop the random one
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404

    # an event with no name of its own is still listed: the address is whatever it has
    other = hub.post("/api/events", json={"name": "Championship / game 2", "date": "2026-10-03"}).json()
    assert other["address"] and other["aliases"] == ""
    other = hub.patch(
        f"/api/events/{other['id']}", json={"visibility": "discoverable", "gallery": True}
    ).json()
    assert other["share_url"].endswith(f"/e/{other['address']}")  # the listed link is the address
    hub.patch(f"/api/events/{other['id']}", json={"visibility": "link"})  # unlisting keeps the address

    # uniqueness and characters: one namespace for addresses and aliases of every event
    assert hub.patch(f"/api/events/{other['id']}", json={"address": "state-finals"}).status_code == 409
    assert hub.patch(f"/api/events/{other['id']}", json={"address": "bad name!"}).status_code == 422
    assert hub.patch(f"/api/events/{other['id']}", json={"aliases": "state-finals"}).status_code == 409

    # private again: every address dies
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "private"})
    assert anon.get("/api/share/state-finals/gallery").status_code == 404
    assert anon.get(f"/api/share/{token}/gallery").status_code == 404
    assert anon.get("/api/discoverable").json() == []


_SEEDED_COLORS = {(220, 30, 30): "red", (30, 220, 30): "green", (30, 30, 220): "blue"}


def _color_name(color):
    """Which photo a guest thumbnail shows. JPEG shifts every channel by a point or two, so compare."""
    return _SEEDED_COLORS[min(_SEEDED_COLORS, key=lambda c: sum((a - b) ** 2 for a, b in zip(c, color, strict=True)))]


def test_a_guest_gallery_is_in_the_events_order_whatever_they_ask_for(hub, anon, event, storage, tmp_path):
    """The owner's setting is the order guests get. They are never told how it was sorted, and asking
    for another order does nothing: a gallery arrives sorted, and the stars behind it stay yours."""
    one = register(hub, event["id"], stem="DSC_1", sha="gal1", shared=True, preview=(220, 30, 30))
    two = register(hub, event["id"], stem="DSC_2", sha="gal2", shared=True, preview=(30, 220, 30))
    three = register(hub, event["id"], stem="DSC_3", sha="gal3", shared=True, preview=(30, 30, 220))
    for pid in (one, two, three):
        store(hub, storage, tmp_path, event, pid)
    hub.patch(f"/api/photos/{three}", json={"rating": 5})
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True}).json()["address"]

    def order(**params):
        listed = anon.get(f"/api/share/{address}/gallery", params=params).json()["photos"]
        return [_color_name(thumb_color(anon, address, p["token"])) for p in listed]

    assert order() == ["blue", "red", "green"]  # the starred one leads, the rest in capture order
    assert order(sort="time") == ["blue", "red", "green"]  # no parameter gets a guest another order
    assert anon.get(f"/api/share/{address}").json() == {
        "name": event["name"],
        "date": event["date"],
        "photo_count": 3,
        "gallery": True,
        "has_numbers": False,
        "notice": "",
    }  # nothing here says how it was sorted, or what you starred

    hub.patch(f"/api/events/{event['id']}", json={"sort": "time"})
    assert order() == ["red", "green", "blue"]  # what the owner chose is what everyone gets


def test_a_link_to_a_photo_dies_when_the_photo_stops_being_shared(hub, anon, event, storage, tmp_path):
    """A token minted while the photo was shared is signed and still valid; access is decided again on every use."""
    unshared = register(hub, event["id"], stem="A", sha="tok-a", shared=True)
    rejected = register(hub, event["id"], stem="B", sha="tok-b", shared=True)
    for pid in (unshared, rejected):
        store(hub, storage, tmp_path, event, pid)
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True}).json()["address"]
    tokens = [p["token"] for p in anon.get(f"/api/share/{address}/gallery").json()["photos"]]
    assert len(tokens) == 2  # one per photo: one is unshared below, the other rejected

    def statuses(token):
        return [anon.get(f"/api/share/{address}/photos/{token}/{v}").status_code for v in ("view", "thumb", "download")]

    assert all(statuses(t) == [200, 200, 200] for t in tokens)

    hub.patch(f"/api/photos/{unshared}", json={"shared": False})
    hub.patch(f"/api/photos/{rejected}", json={"decision": "reject"})
    assert anon.get(f"/api/share/{address}/gallery").json()["photos"] == []
    assert all(statuses(t) == [404, 404, 404] for t in tokens)


def test_a_download_keeps_a_name_that_is_not_ascii(hub, guest, event, storage, tmp_path):
    r = guest.get(share_photo(hub, storage, tmp_path, event, '写真"1') + "/download")
    assert r.status_code == 200
    assert r.headers["content-disposition"] == (
        "attachment; filename=\"___1.jpg\"; filename*=UTF-8''%E5%86%99%E7%9C%9F%221.jpg"
    )


def test_a_guest_is_told_a_photo_cannot_be_read_but_not_where_it_is_kept(hub, guest, event, storage, tmp_path, copyparty_server):
    url = share_photo(hub, storage, tmp_path, event, "GONE") + "/download"
    for f in copyparty_server["disk"].rglob("GONE.jpeg"):
        f.unlink()
    r = guest.get(url)
    assert r.status_code == 503 and "can't be reached" in r.json()["detail"]
    assert event["folder"] not in r.text and "/photos" not in r.text


def test_a_download_is_logged_with_the_event_and_the_file_name(hub, anon, event, storage, tmp_path):
    """So the Security page can say which event and photo it was without a database lookup."""
    url = share_photo(hub, storage, tmp_path, event, "IMG_0042")
    assert anon.get(url + "/download").status_code == 200
    (photo,) = hub.get(f"/api/events/{event['id']}/photos").json()
    (logged,) = [e for e in hub.get("/api/security/events").json() if e["kind"] == "download"]
    assert logged["detail"] == f'event {event["id"]} "{event["name"]}", photo {photo["id"]} (IMG_0042)'
