"""Limits on what a stranger can ask for.

A token bucket per client IP, sized by what the call actually costs. The shape matters: a photo gallery
asks for a screenful of thumbnails at once, and everyone on one wifi shares a public IP — so a flat
"N per minute" turns an ordinary page load into a 429 for the whole room. Thumbnails therefore get room
to arrive in a burst, the selfie search (a face model per call) does not, and a refusal says how long
to wait instead of just saying no.
"""

import math
import time

from fastapi import HTTPException, Request


def client_ip(request: Request) -> str:
    # Behind the Cloudflare tunnel every request comes from cloudflared; the real client is in this
    # header. Someone on the LAN could forge it, which only lets them dodge their own rate limit.
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")


class RateLimit:
    """`burst` calls back to back, refilling at `per_minute`. In memory: resets on restart."""

    def __init__(self, burst: int, per_minute: float, what: str = "requests"):
        self.burst, self.per_minute, self.what = float(burst), per_minute, what
        self._tokens: dict[str, tuple[float, float]] = {}  # ip -> (tokens left, when they were counted)
        _LIMITS.append(self)

    def __call__(self, request: Request) -> None:
        now = time.monotonic()
        ip = client_ip(request)
        tokens, seen = self._tokens.get(ip, (self.burst, now))
        tokens = min(self.burst, tokens + (now - seen) * self.per_minute / 60)
        if tokens < 1:
            wait = max(1, math.ceil((1 - tokens) * 60 / self.per_minute))
            raise HTTPException(
                429,
                f"Too many {self.what} at once — try again in about {wait}s.",
                headers={"Retry-After": str(wait)},
            )
        self._tokens[ip] = (tokens - 1, now)
        if len(self._tokens) > 10_000:  # a busy day of visitors; don't hold every IP forever
            self._prune(now)

    def _prune(self, now: float) -> None:
        """Forget buckets that have refilled: those visitors look like new ones anyway."""
        for ip, (tokens, seen) in list(self._tokens.items()):
            if tokens + (now - seen) * self.per_minute / 60 >= self.burst:
                del self._tokens[ip]

    def reset(self) -> None:
        """Empty every bucket. Only tests need this; limiters live for the life of the process."""
        self._tokens.clear()


_LIMITS: list[RateLimit] = []  # every limiter made, so tests can reset *all* of them and not a list


def reset_limits() -> None:
    for limit in _LIMITS:
        limit.reset()
