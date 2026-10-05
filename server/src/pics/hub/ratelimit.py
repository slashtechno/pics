"""How often a stranger may ask for the same thing.

Enforced by middleware (`RateLimits`, registered in hub/app.py beside the header middleware), so no
route handler has to remember that a limit exists: `limited()` is the one place that decides, and it
takes a path.

Only calls that *do work* are limited. Reading a photo is a file off disk, and the access control there
is the event's address and its signed links — a limit on reads protects nothing and refuses a whole
wifi network that shares one public IP. What's left is a render (a download), a face model (a selfie
search) and a password guess (login).
"""

import math
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


def client_ip(request: Request) -> str:
    # Behind the Cloudflare tunnel every request comes from cloudflared; the real client is in this
    # header. Someone on the LAN could forge it, which only lets them dodge their own rate limit.
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")


_LIMITS: list["RateLimit"] = []  # every limiter made, so tests reset *all* of them and not a list


class RateLimit:
    """At most `limit` calls per `window_s` per client IP. In memory: resets on restart, one process."""

    def __init__(self, limit: int, window_s: float, what: str):
        self.limit, self.window_s, self.what = limit, window_s, what
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        _LIMITS.append(self)

    def wait(self, request: Request) -> float | None:
        """`None` if this call is allowed — and counted — else the seconds until it would be."""
        now = time.monotonic()
        hits = self._hits[client_ip(request)]
        while hits and now - hits[0] >= self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            return self.window_s - (now - hits[0])
        hits.append(now)
        return None

    def reset(self) -> None:
        self._hits.clear()


# Every one of these is work: a render with a watermark and a hidden mark; a face model run on a Pi;
# a password being guessed. Each limit sits above what a person can do by hand — a guest's own download
# button takes one press every two seconds (web/src/lib/guard.svelte.ts) — so only a script reaches it.
DOWNLOADS = RateLimit(120, 60, "downloads")
SELFIES = RateLimit(20, 60, "selfie searches")
LOGINS = RateLimit(5, 60, "login attempts")


def limited(path: str) -> RateLimit | None:
    """The policy, in one screen. Matched by what a path ends in, so a route can be moved or renamed
    without this table going stale — and the tests drive each of these endpoints for real."""
    if path.endswith("/download"):
        return DOWNLOADS
    if path.endswith("/search/selfie"):
        return SELFIES
    if path == "/api/auth/login":
        return LOGINS
    return None


class RateLimits(BaseHTTPMiddleware):
    """Refuses before any route runs, and says how long to wait rather than just saying no — "wait a
    minute" is a poor answer when the window ends in three seconds."""

    async def dispatch(self, request: Request, call_next):
        limit = limited(request.url.path)
        wait = limit.wait(request) if limit else None
        if wait is not None:
            seconds = max(1, math.ceil(wait))
            return JSONResponse(
                {"detail": f"Too many {limit.what} — try again in about {seconds}s."},
                status_code=429,
                headers={"Retry-After": str(seconds)},
            )
        return await call_next(request)


def reset_limits() -> None:
    for limit in _LIMITS:
        limit.reset()
