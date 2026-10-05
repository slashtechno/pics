"""The event notice: the short markdown line under a gallery's title.

The only owner text a guest page draws as markup: markdown-it with raw HTML off, then an nh3 whitelist
(`TAGS`, http/https/mailto links). Anything else shows as text. Never render owner text another way.
"""

import nh3
from markdown_it import MarkdownIt

MAX_NOTICE = 600

# Raw HTML off, addresses linkified, and a single newline is a line break — people write notices in
# lines, and commonmark would otherwise fold them into one paragraph.
_md = MarkdownIt("commonmark", {"html": False, "linkify": True, "breaks": True}).enable("linkify")

TAGS = {"p", "br", "strong", "em", "a"}
ATTRIBUTES = {"a": {"href"}}


def notice_html(text: str) -> str:
    """The notice as HTML the gallery can draw. Empty in, empty out."""
    if not text.strip():
        return ""
    return nh3.clean(
        _md.render(text),
        tags=TAGS,
        attributes=ATTRIBUTES,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer",
        strip_comments=True,
    )
