import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


def client_ip(request: Request) -> str:
    # Behind the Cloudflare tunnel every request comes from cloudflared; the real client is in this
    # header. Someone on the LAN could forge it, which only lets them dodge their own rate limit.
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")


class RateLimit:
    """At most `limit` calls per `window_s` per client IP. In memory: resets on restart, fine for one process."""

    def __init__(self, limit: int, window_s: float):
        self.limit, self.window_s = limit, window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def __call__(self, request: Request) -> None:
        now = time.monotonic()
        hits = self._hits[client_ip(request)]
        while hits and now - hits[0] > self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
        hits.append(now)
