"""The copy a stranger downloads: metadata stripped, optionally watermarked, and by default reduced.

Reduced (each event's default): at phone or social-media size it looks the same as the original. Side by
side at 100%, the original has 5-6x the pixels (on a 20-24 MP camera) and none of the recompression.
"""

import io

from PIL import Image

REDUCED_EDGE = 2400  # the long edge of every reduced copy pics makes: guest downloads AND small exports.
# One source of truth for the whole app: at this size the compression and the embedded-JPEG fallback
# are indistinguishable from the original at a glance (docs/storage.md).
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


def _stamp(img: Image.Image, mark: Image.Image) -> Image.Image:
    width = int(img.width * MARK_WIDTH)
    scaled = mark.resize((width, max(1, int(mark.height * width / mark.width))), Image.Resampling.LANCZOS)
    alpha = scaled.getchannel("A").point(lambda a: int(a * MARK_OPACITY))
    scaled.putalpha(alpha)
    margin = int(img.width * MARK_MARGIN)
    out = img.convert("RGBA")
    out.alpha_composite(scaled, (img.width - scaled.width - margin, img.height - scaled.height - margin))
    return out.convert("RGB")
