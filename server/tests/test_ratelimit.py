"""The limiter: a plain window per client IP, and the policy that says what gets one.

The policy is the part worth pinning down — what a stranger may repeat, and what must never be
limited (reads: a whole wifi shares a public IP, and a gallery is hundreds of thumbnails).
"""

import pytest

from pics.hub.ratelimit import DOWNLOADS, LOGINS, SELFIES, RateLimit, limited, reset_limits


class Clock:
    """Stands in for `time.monotonic`, so a minute costs nothing."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Request:
    """Just what `client_ip` reads off a request."""

    def __init__(self, ip: str = "1.2.3.4") -> None:
        self.headers = {"cf-connecting-ip": ip}
        self.client = None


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
    assert limit.wait(Request("1.2.3.4")) is None
    assert limit.wait(Request("5.6.7.8")) is None  # another address is another window
    assert limit.wait(Request("1.2.3.4")) is not None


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
