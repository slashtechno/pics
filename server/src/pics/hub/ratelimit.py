"""How often a stranger may ask for the same thing.

Enforced by middleware (`RateLimits`, registered in hub/app.py beside the header middleware), so no
route handler has to remember that a limit exists: `limited()` is the one place that decides, and it
takes a path.

Only calls that *do work* are limited. Reading a photo is a file off disk, and the access control there
is the event's address and its signed links — a limit on reads protects nothing and refuses a whole
wifi network that shares one public IP. What's left is a render (a download), a face model (a selfie
search) and a password guess (login).
"""

import ipaddress
import math
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


def _is_local(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False  # not an IP, e.g. Starlette's TestClient peer "testclient": nothing real, so not trusted
    return ip.is_loopback or ip.is_private


def client_ip(request: Request, behind_tunnel: bool = False) -> str:
    """The address a limit counts. Only the guest app sits behind the Cloudflare tunnel, which connects from
    loopback or a private address and puts the real client in cf-connecting-ip. The owner app is reached
    from the LAN or tailnet, where anyone can send that header, so it never reads it. No peer at all
    means a unix socket, which is local too."""
    peer = request.client.host if request.client else None
    if behind_tunnel and (peer is None or _is_local(peer)):
        return request.headers.get("cf-connecting-ip") or peer or "?"
    return peer or "?"


_LIMITS: list["RateLimit"] = []  # every limiter made, so tests reset *all* of them and not a list


class RateLimit:
    """At most `limit` calls per `window_s` per client IP. In memory: resets on restart, one process."""

    def __init__(self, limit: int, window_s: float, what: str):
        self.limit, self.window_s, self.what = limit, window_s, what
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._swept_at = 0.0
        _LIMITS.append(self)

    def wait(self, request: Request, behind_tunnel: bool = False) -> float | None:
        """`None` if this call is allowed — and counted — else the seconds until it would be."""
        now = time.monotonic()
        self._forget_idle(now)
        hits = self._hits[client_ip(request, behind_tunnel)]
        while hits and now - hits[0] >= self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            return self.window_s - (now - hits[0])
        hits.append(now)
        return None

    def _forget_idle(self, now: float) -> None:
        """Drop addresses with no hit in the window, at most once a window, so `_hits` doesn't grow with every IP ever seen."""
        if now - self._swept_at < self.window_s:
            return
        self._swept_at = now
        for ip in [ip for ip, hits in self._hits.items() if not hits or now - hits[-1] >= self.window_s]:
            del self._hits[ip]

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

    def __init__(self, app, behind_tunnel: bool = False):
        super().__init__(app)
        self.behind_tunnel = behind_tunnel

    async def dispatch(self, request: Request, call_next):
        request.state.client_ip = client_ip(request, self.behind_tunnel)  # what routes and the security log read
        limit = limited(request.url.path)
        wait = limit.wait(request, self.behind_tunnel) if limit else None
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
