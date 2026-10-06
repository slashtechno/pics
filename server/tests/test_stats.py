"""Anonymous activity counters: counted once per thing, no one identifiable, never able to break a guest request."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from pics.hub.app import create_guest_app
from pics.hub.stats.models import Stat
from tests.helpers import register, store

TUNNEL = {"CF-Connecting-IP": "8.8.8.8"}  # an address in the United States
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Mobile/15E148 Instagram 300.0.0.1"
)


def rows(hub) -> list[Stat]:
    with hub.app.state.sessions() as db:
        return list(db.scalars(select(Stat)))


def stats(hub, event) -> dict:
    return hub.get(f"/api/events/{event['id']}/stats").json()


@pytest.fixture
def tunnel(hub) -> TestClient:
    """The guest surface as the Cloudflare tunnel reaches it: from a loopback peer, so its headers are believed."""
    return TestClient(create_guest_app(hub.app), client=("127.0.0.1", 50000))


@pytest.fixture
def shared_event(hub, event, storage, tmp_path):
    """An event guests can reach, with one shared photo on the NAS. Returns (address, photo token, photo id)."""
    hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True})
    pid = register(hub, event["id"], kinds=("jpeg",), shared=True)
    store(hub, storage, tmp_path, hub.get(f"/api/events/{event['id']}").json(), pid)
    address = hub.get(f"/api/events/{event['id']}").json()["address"]
    token = hub.get(f"/api/share/{address}/gallery").json()["photos"][0]["token"]
    return address, token, pid


def test_repeat_visits_add_to_one_row_not_new_ones(hub, shared_event, tunnel):
    address, _, _ = shared_event
    for _ in range(2):
        tunnel.get(f"/api/share/{address}", headers=TUNNEL)
    assert [(r.photo_id, r.count) for r in rows(hub) if r.kind == "visit"] == [(0, 2)]


def test_a_visit_keeps_country_system_and_browser_but_no_address(hub, event, shared_event, tunnel):
    address, _, _ = shared_event
    tunnel.get(f"/api/share/{address}", headers={**TUNNEL, "User-Agent": IPHONE})
    body = stats(hub, event)
    assert [(c["label"], c["count"]) for c in body["countries"]] == [("US", 1)]
    assert [s["label"] for s in body["systems"]] == ["iOS"]
    assert [b["label"] for b in body["browsers"]] == ["Instagram"]
    stored = " ".join(f"{r.kind} {r.label}" for r in rows(hub))
    assert "8.8.8.8" not in stored and "Mobile/15E148" not in stored


def test_a_forged_address_header_is_ignored_off_the_tunnel(hub, event, shared_event, anon):
    """The owner port is reachable from the LAN, where anyone can type a forwarding header."""
    address, _, _ = shared_event
    anon.get(f"/api/share/{address}", headers=TUNNEL)
    assert stats(hub, event)["countries"] == []


def test_views_and_downloads_count_per_photo_but_thumbnails_do_not(hub, event, shared_event, tunnel):
    address, token, pid = shared_event
    for variant in ("thumb", "thumb", "view", "download"):
        assert tunnel.get(f"/api/share/{address}/photos/{token}/{variant}", headers=TUNNEL).status_code == 200
    body = stats(hub, event)
    assert body["totals"]["views"] == 1 and body["totals"]["downloads"] == 1
    assert body["top_photos"] == [{"photo_id": pid, "views": 1, "downloads": 1}]


def test_searches_are_counted(hub, event, shared_event, tunnel):
    address, _, _ = shared_event
    tunnel.get(f"/api/share/{address}/search/number/23", headers=TUNNEL)
    assert stats(hub, event)["totals"]["searches"] == 1


def test_a_visit_whose_labels_cannot_be_read_still_loads(hub, event, shared_event, tunnel, monkeypatch):
    address, _, _ = shared_event

    def boom(request):
        raise RuntimeError("bad user agent")

    monkeypatch.setattr("pics.hub.stats.visitor.labels", boom)
    assert tunnel.get(f"/api/share/{address}", headers=TUNNEL).status_code == 200
    assert stats(hub, event)["totals"]["visits"] == 0


def test_a_failing_counter_does_not_fail_the_request(hub, event, shared_event, tunnel, monkeypatch):
    address, _, _ = shared_event

    def boom(*args, **kwargs):
        raise RuntimeError("database is locked")

    monkeypatch.setattr("pics.hub.stats.log._bump", boom)
    assert tunnel.get(f"/api/share/{address}", headers=TUNNEL).status_code == 200


def test_stats_are_owner_only(hub, event, anon, guest):
    assert anon.get(f"/api/events/{event['id']}/stats").status_code == 401
    assert guest.get(f"/api/events/{event['id']}/stats").status_code == 404


def test_deleting_an_event_takes_its_stats_with_it(hub, event, shared_event, guest):
    address, _, _ = shared_event
    guest.get(f"/api/share/{address}", headers=TUNNEL)
    assert rows(hub)
    with hub.app.state.sessions() as db:
        from pics.hub.events.models import Event

        db.delete(db.get(Event, event["id"]))
        db.commit()
    assert rows(hub) == []
