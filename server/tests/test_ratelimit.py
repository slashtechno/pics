"""The limiter's shape, with a clock a test can wind forward.

A burst, then a steady refill — and a refusal that says how long to wait. What the numbers are is a
policy decision (share/routes.py states it per call); that the shape is a bucket, not a cliff, is here.
"""

import pytest
from fastapi import HTTPException

from pics.hub.ratelimit import RateLimit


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
    return clock


def test_a_burst_then_a_steady_refill(clock):
    limit = RateLimit(3, 60, "thumbnail requests")  # three at once, then one a second
    for _ in range(3):
        limit(Request())

    with pytest.raises(HTTPException) as refused:
        limit(Request())
    assert refused.value.status_code == 429 and "1s" in refused.value.detail

    clock.now += 1.0  # one token came back
    limit(Request())
    with pytest.raises(HTTPException):
        limit(Request())


def test_a_refusal_says_how_long_to_wait(clock):
    limit = RateLimit(1, 6, "downloads")  # one at once, then one every ten seconds
    limit(Request())

    with pytest.raises(HTTPException) as refused:
        limit(Request())
    assert refused.value.headers["Retry-After"] == "10"
    assert "Too many downloads" in refused.value.detail and "about 10s" in refused.value.detail


def test_every_visitor_has_their_own_bucket(clock):
    limit = RateLimit(1, 60)
    limit(Request("1.2.3.4"))
    limit(Request("5.6.7.8"))  # another address is another bucket
    with pytest.raises(HTTPException):
        limit(Request("1.2.3.4"))


def test_a_refilled_bucket_is_dropped_rather_than_remembered_forever(clock):
    """A day of visitors mustn't leave a dict of every IP that ever looked at a photo."""
    limit = RateLimit(1, 60)
    limit(Request("1.2.3.4"))
    limit(Request("5.6.7.8"))
    assert len(limit._tokens) == 2

    clock.now += 60  # both buckets are full again, so neither visitor is distinguishable from a new one
    limit._prune(clock.now)
    assert limit._tokens == {}
