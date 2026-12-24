"""Browser hardening and crawler policy: response headers on every route, the AI-crawler block, and
`same_origin`, the CSRF check cookie-authenticated writes use.

The CSP's script-src comes from the <meta> tag SvelteKit writes with hashes of its inline scripts.
Share links carry secret tokens, so they must never leak via referrer (and must never be indexed).
AI crawlers are refused outright below, not just robots.txt-ed: robots.txt is a politeness signal,
not enforcement. Search engines may read pages, but nothing is indexed: every
response says noindex, the portfolio included.
"""

import re

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

# The same list as web/static/robots.txt (a politeness file people expect to edit);
# test_security keeps the two in step. Matched on the raw user-agent.
AI_CRAWLERS = (
    "GPTBot",
    "ChatGPT-User",
    "OAI-SearchBot",
    "ClaudeBot",
    "anthropic-ai",
    "Claude-Web",
    "Claude-User",
    "Google-Extended",
    "GoogleOther",
    "PerplexityBot",
    "Perplexity-User",
    "Applebot",
    "Amazonbot",
    "Bytespider",
    "Meta-ExternalAgent",
    "Meta-ExternalFetcher",
    "CCBot",
    "DuckAssistBot",
    "cohere-ai",
    "cohere-training-data-crawler",
    "Diffbot",
    "img2dataset",
    "ImagesiftBot",
)
_AI_PATTERN = re.compile("|".join(AI_CRAWLERS), re.IGNORECASE)

HEADERS = {
    "Content-Security-Policy": "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",  # share links carry secret tokens; never leak them to other sites
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    # never indexed (tokens in links), never used for AI training (noai/noimageai are the de-facto
    # directives DeviantArt and others honor; the strict bot list is robots.txt, served by the SPA mount)
    "X-Robots-Tag": "noindex, noai, noimageai",
}


def same_origin(request: Request) -> bool:
    """For cookie-authenticated writes: the browser's Origin must be this site (CSRF defence on top of SameSite)."""
    origin = request.headers.get("origin")
    return origin is not None and origin.split("://", 1)[-1] == request.headers.get("host")


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        ua = request.headers.get("user-agent", "")
        if _AI_PATTERN.search(ua):
            return JSONResponse({"detail": "AI crawlers not allowed"}, status_code=403)  # every route, outright
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        return response
