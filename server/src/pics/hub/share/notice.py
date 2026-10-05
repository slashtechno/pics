"""The event notice: the short markdown line under a gallery's title.

One function, and two libraries doing the parts you shouldn't hand-roll — markdown-it parses, nh3
sanitizes. Two rules hold it together:

- **Raw HTML stays off.** `html=False` makes markdown-it escape anything tag-shaped in the source, so
  the only tags in the output are ones markdown-it emitted itself. nh3 then keeps just the subset we
  draw (`p`, `br`, `strong`, `em`, `a`) and http/https/mailto links. `<script>`, `onerror=`,
  `javascript:` — none of it survives, whatever the notice says.
- **Nothing is drawn that wasn't whitelisted.** A notice is the owner's text shown to strangers, so
  the failure mode we accept is "an unsupported tag shows as its text", never "a tag reaches a guest".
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
