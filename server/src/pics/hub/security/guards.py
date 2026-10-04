"""Request-level protections: security headers, and keeping owner routes off the internet."""

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

# Headers only a reverse proxy or tunnel adds. A request carrying any of them came from outside the
# LAN/tailnet. Deliberately not "is the client IP private": X-Forwarded-For can be forged to look private.
PROXY_HEADERS = ("cf-connecting-ip", "x-forwarded-for", "forwarded", "tailscale-funnel-request")

HEADERS = {
    # script-src comes from the <meta> CSP SvelteKit writes with hashes of its inline scripts
    "Content-Security-Policy": "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",  # share links carry secret tokens; never leak them to other sites
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    # Share pages sit behind unguessable tokens; a link that leaks to a search engine must not stay there (X-Robots-Tag)
    "X-Robots-Tag": "noindex",
}


def came_through_proxy(request: Request) -> bool:
    return any(h in request.headers for h in PROXY_HEADERS)


def same_origin(request: Request) -> bool:
    """For cookie-authenticated writes: the browser's Origin must be this site (CSRF defence on top of SameSite)."""
    origin = request.headers.get("origin")
    return origin is not None and origin.split("://", 1)[-1] == request.headers.get("host")


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        return response
