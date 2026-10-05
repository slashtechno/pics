"""The limiter: a plain window per client IP, and the policy that says what gets one.

The policy is the part worth pinning down — what a stranger may repeat, and what must never be
limited (reads: a whole wifi shares a public IP, and a gallery is hundreds of thumbnails).
"""

import pytest
from fastapi.testclient import TestClient

from pics.hub.app import create_guest_app
from pics.hub.ratelimit import DOWNLOADS, LOGINS, SELFIES, RateLimit, client_ip, limited, reset_limits
from tests.conftest import OWNER_PW
from tests.helpers import register, store


class Clock:
    """Stands in for `time.monotonic`, so a minute costs nothing."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Request:
    """Just what `client_ip` reads off a request: the tunnel's header and the socket peer."""

    def __init__(self, header: str | None = "1.2.3.4", peer: str | None = None) -> None:
        self.headers = {"cf-connecting-ip": header} if header else {}
        self.client = type("Peer", (), {"host": peer})() if peer is not None else None


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr("pics.hub.ratelimit.time.monotonic", clock)
    reset_limits()
    return clock


def test_a_window_allows_its_limit_then_says_how_long(clock):
    limit = RateLimit(3, 60, "downloads")
    for _ in range(3):
        assert limit.wait(Request()) is None  # allowed, and counted

    wait = limit.wait(Request())
    assert wait is not None and 55 < wait <= 60  # refused, and told how long

    clock.now += 60  # the window slides off
    assert limit.wait(Request()) is None


def test_the_wait_shrinks_as_the_window_slides(clock):
    limit = RateLimit(1, 60, "downloads")
    limit.wait(Request())
    clock.now += 30
    wait = limit.wait(Request())
    assert wait is not None and 29 < wait <= 30


def test_every_visitor_has_their_own_window(clock):
    limit = RateLimit(1, 60, "downloads")
    assert limit.wait(Request("1.2.3.4"), behind_tunnel=True) is None
    assert limit.wait(Request("5.6.7.8"), behind_tunnel=True) is None  # another address is another window
    assert limit.wait(Request("1.2.3.4"), behind_tunnel=True) is not None


def test_without_the_tunnel_a_forged_header_does_not_buy_a_new_window(clock):
    limit = RateLimit(1, 60, "downloads")
    assert limit.wait(Request("1.2.3.4", peer="192.168.1.5")) is None
    assert limit.wait(Request("5.6.7.8", peer="192.168.1.5")) is not None  # same peer: same window


@pytest.mark.parametrize("peer", ["127.0.0.1", "::1", "10.0.0.5", "192.168.1.9", "172.18.0.2", None])
def test_behind_the_tunnel_a_local_peer_is_believed(peer):
    assert client_ip(Request("198.51.100.7", peer), behind_tunnel=True) == "198.51.100.7"


@pytest.mark.parametrize("peer", ["93.184.216.34", "8.8.8.8", "2606:4700::1111", "testclient"])
def test_behind_the_tunnel_any_other_peer_is_not(peer):
    assert client_ip(Request("198.51.100.7", peer), behind_tunnel=True) == peer


@pytest.mark.parametrize("peer", ["127.0.0.1", "192.168.1.9", "93.184.216.34"])
def test_without_the_tunnel_the_header_is_never_read(peer):
    assert client_ip(Request("198.51.100.7", peer)) == peer


def test_an_idle_address_is_forgotten(clock):
    limit = RateLimit(3, 60, "downloads")
    limit.wait(Request("198.51.100.1"), behind_tunnel=True)
    clock.now += 120
    limit.wait(Request("198.51.100.2"), behind_tunnel=True)
    assert list(limit._hits) == ["198.51.100.2"]


# --- the real apps: who counts as one visitor ------------------------------------------------------

WRONG = {"password": "not-the-password"}


@pytest.mark.parametrize("peer", ["93.184.216.34", "192.168.1.5", "127.0.0.1"])
def test_the_owner_app_ignores_a_forged_header_whoever_the_peer_is(hub, peer):
    """Anyone on the LAN can send cf-connecting-ip, so the login limit counts the socket peer."""
    client = TestClient(hub.app, client=(peer, 5000))
    attempts = [
        client.post("/api/auth/login", json=WRONG, headers={"CF-Connecting-IP": f"198.51.100.{i}"}) for i in range(6)
    ]
    assert [r.status_code for r in attempts] == [401] * 5 + [429]
    assert int(attempts[-1].headers["Retry-After"]) >= 1


def _download_url(hub, event, storage, tmp_path):
    pid = register(hub, event["id"], stem="DSC_9", sha="peers", shared=True)
    store(hub, storage, tmp_path, event, pid)
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True}).json()["address"]
    token = TestClient(create_guest_app(hub.app)).get(f"/api/share/{address}/gallery").json()["photos"][0]["token"]
    return f"/api/share/{address}/photos/{token}/download"


def test_the_guest_app_counts_each_visitor_the_tunnel_reports(hub, event, storage, tmp_path):
    url = _download_url(hub, event, storage, tmp_path)
    tunnel = TestClient(create_guest_app(hub.app), client=("192.168.1.5", 5000))
    for i in range(DOWNLOADS.limit + 5):  # more than one window's worth, from a different visitor each time
        r = tunnel.get(url, headers={"CF-Connecting-IP": f"198.51.100.{i}"})
        assert r.status_code == 200, i


def test_the_guest_app_does_not_believe_the_header_from_a_public_peer(hub, event, storage, tmp_path):
    url = _download_url(hub, event, storage, tmp_path)
    stranger = TestClient(create_guest_app(hub.app), client=("93.184.216.34", 5000))
    codes = [
        stranger.get(url, headers={"CF-Connecting-IP": f"198.51.100.{i}"}).status_code for i in range(DOWNLOADS.limit + 1)
    ]
    assert codes == [200] * DOWNLOADS.limit + [429]


def test_the_security_log_names_the_real_visitor_on_the_guest_app_and_the_peer_on_the_owner_app(hub, event):
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"}).json()["address"]
    bad = f"/api/share/{address}/photos/not-a-token/thumb"
    TestClient(create_guest_app(hub.app), client=("192.168.1.5", 5000)).get(bad, headers={"CF-Connecting-IP": "198.51.100.9"})
    TestClient(hub.app, client=("10.0.0.6", 5000)).get(bad, headers={"CF-Connecting-IP": "198.51.100.10"})
    seen = [e["ip"] for e in hub.get("/api/security/events").json() if e["kind"] == "bad_token"]
    assert sorted(seen) == ["10.0.0.6", "198.51.100.9"]


def test_the_work_is_limited():
    assert limited("/api/share/abc/photos/tok/download") is DOWNLOADS
    assert limited("/api/share/abc/search/selfie") is SELFIES
    assert limited("/api/auth/login") is LOGINS


def test_reads_are_not_limited():
    """The bug this table now prevents: a gallery is a screenful of thumbnails and a room shares one
    public IP, so anything a guest reads has to be free."""
    for path in (
        "/api/share/abc/photos/tok/thumb",
        "/api/share/abc/photos/tok/view",
        "/api/share/abc/gallery",
        "/api/share/abc",
        "/api/share/abc/search/number/23",
        "/api/discoverable",
        "/api/profile",
        "/api/events/2/photos",
    ):
        assert limited(path) is None, path


def test_a_whole_wifi_can_read_a_gallery_but_not_scrape_downloads(hub, anon, guest, event, storage, tmp_path):
    """One public IP is a whole room. Reading is free — hundreds of thumbnails in a row are fine — and
    the one thing that costs a render per call is the thing that is limited, with a wait in the
    refusal so a guest knows what to do."""
    pid = register(hub, event["id"], stem="DSC_9", sha="limits", shared=True)
    store(hub, storage, tmp_path, event, pid)
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link", "gallery": True}).json()["address"]
    token = anon.get(f"/api/share/{address}/gallery").json()["photos"][0]["token"]
    url = f"/api/share/{address}/photos/{token}"

    for _ in range(300):  # scrolling a gallery, and reloading it, on one wifi
        assert anon.get(f"{url}/thumb").status_code == 200
        assert anon.get(f"{url}/view").status_code == 200

    # Downloads are the work, so they are the ones counted — and the guest surface enforces it too,
    # since that is the app a tunnel forwards. A guest saving a whole event by hand passes easily.
    for _ in range(120):
        assert guest.get(f"/api/share/{address}/photos/{token}/download").status_code == 200

    refused = guest.get(f"/api/share/{address}/photos/{token}/download")
    assert refused.status_code == 429
    assert int(refused.headers["Retry-After"]) >= 1
    assert "try again in about" in refused.json()["detail"]


def test_login_guessing_is_stopped_by_the_real_middleware(anon):
    for _ in range(5):
        assert anon.post("/api/auth/login", json=WRONG).status_code == 401
    refused = anon.post("/api/auth/login", json=WRONG)
    assert refused.status_code == 429
    assert int(refused.headers["Retry-After"]) >= 1
    assert "try again in about" in refused.json()["detail"]
    # the right password waits too, and a forged tunnel header doesn't buy a fresh window
    assert anon.post("/api/auth/login", json={"password": OWNER_PW}).status_code == 429
    forged = anon.post("/api/auth/login", json=WRONG, headers={"CF-Connecting-IP": "198.51.100.77"})
    assert forged.status_code == 429


def test_selfie_searches_are_limited_before_any_face_work_happens(hub, anon, event):
    address = hub.patch(f"/api/events/{event['id']}", json={"visibility": "link"}).json()["address"]
    not_a_photo = {"selfie": ("me.jpg", b"not an image")}
    for _ in range(SELFIES.limit):
        assert anon.post(f"/api/share/{address}/search/selfie", files=not_a_photo).status_code == 422
    refused = anon.post(f"/api/share/{address}/search/selfie", files=not_a_photo)
    assert refused.status_code == 429 and int(refused.headers["Retry-After"]) >= 1
    assert "try again in about" in refused.json()["detail"]
