"""The owner's identity: one website and one Instagram, set once in the settings.

Two renderings of each, so nothing has to guess:

- **display** — what a watermark says: `example.com`, `@you` (no scheme, no `instagram.com/`)
- **url** — what the home page links to: `https://example.com`, `https://instagram.com/you`

Input is forgiving (`https://www.example.com/`, `instagram.com/you`, `@you` all work) because the
owner types these by hand. Per event, the owner picks which of the two the watermark carries.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Identity:
    display: str
    url: str


def _without_scheme(value: str) -> str:
    return re.sub(r"^https?://", "", value.strip(), flags=re.IGNORECASE)


def website(value: str) -> Identity | None:
    host = _without_scheme(value).removeprefix("www.").rstrip("/")
    return Identity(host, f"https://{host}") if host else None


def instagram(value: str) -> Identity | None:
    handle = re.sub(r"^(www\.)?instagram\.com/", "", _without_scheme(value), flags=re.IGNORECASE).strip("@/")
    return Identity(f"@{handle}", f"https://instagram.com/{handle}") if handle else None


def watermark_lines(owner, want_website: bool, want_instagram: bool) -> list[str]:
    """The mark's lines for one event: only what's configured, in the order the owner wants them read."""
    parts = ((want_website, website(owner.website)), (want_instagram, instagram(owner.instagram)))
    return [identity.display for want, identity in parts if want and identity]


def profile(owner) -> dict[str, dict[str, str] | None]:
    """What the public home page shows: both identities, in both renderings."""
    return {
        "website": {"display": w.display, "url": w.url} if (w := website(owner.website)) else None,
        "instagram": {"display": i.display, "url": i.url} if (i := instagram(owner.instagram)) else None,
    }
