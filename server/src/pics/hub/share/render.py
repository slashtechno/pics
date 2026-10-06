"""The copy a stranger downloads: metadata stripped, optionally watermarked, and by default reduced.

Reduced (each event's default): at phone or social-media size it looks the same as the original. Side by
side at 100%, the original has 5-6x the pixels (on a 20-24 MP camera) and none of the recompression.
"""

import io

from PIL import Image

from pics.hub.events.models import Event
from pics.hub.settings.effective import RuntimeOut
from pics.hub.share import hidden, identity
from pics.hub.share.watermark import watermark

REDUCED_EDGE = 2400  # long edge of every reduced copy: guest downloads and reduced exports (docs/storage.md)
REDUCED_QUALITY, FULL_QUALITY = 85, 95
MARK_WIDTH = 0.18  # watermark width as a share of the photo's width
MARK_MARGIN = 0.02  # gap to the bottom-right corner, as a share of the photo's width
MARK_OPACITY = 0.6


def render(img: Image.Image, mark: Image.Image | None, artist: str, reduced: bool) -> bytes:
    """`img` upright; opened with edge=REDUCED_EDGE when `reduced`, at full size otherwise."""
    if mark:
        img = _stamp(img, mark)
    exif = Image.Exif()  # fresh: drops GPS, serial numbers and everything else from the camera
    if artist:
        exif[0x013B] = artist  # Artist
        exif[0x8298] = f"© {artist}"  # Copyright
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=REDUCED_QUALITY if reduced else FULL_QUALITY, optimize=True, exif=exif.tobytes())
    return buf.getvalue()


def render_for_event(
    img: Image.Image, event: Event, runtime: RuntimeOut, reduced: bool, *, stamp: bool, hidden_mark: bool
) -> bytes:
    """`render` with the event's identity lines in a visible watermark when `stamp`, and its hidden mark
    when `hidden_mark`. Guests get what the event is set to; an export can choose either way."""
    lines = identity.watermark_lines(runtime, event.watermark_website, event.watermark_instagram)
    mark = watermark(tuple(lines)) if stamp else None
    body = render(img, mark, runtime.artist, reduced)
    return hidden.embed(body, hidden.payload_for(event.id, event.folder)) if hidden_mark else body


def _stamp(img: Image.Image, mark: Image.Image) -> Image.Image:
    width = int(img.width * MARK_WIDTH)
    scaled = mark.resize((width, max(1, int(mark.height * width / mark.width))), Image.Resampling.LANCZOS)
    alpha = scaled.getchannel("A").point(lambda a: int(a * MARK_OPACITY))
    scaled.putalpha(alpha)
    margin = int(img.width * MARK_MARGIN)
    out = img.convert("RGBA")
    out.alpha_composite(scaled, (img.width - scaled.width - margin, img.height - scaled.height - margin))
    return out.convert("RGB")
