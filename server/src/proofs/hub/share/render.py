"""The copy a stranger downloads: smaller, recompressed, optionally watermarked, metadata stripped.

At phone or Instagram size it looks the same as the original. Side by side at 100%, the
original has 5-6x the pixels (on a 20-24 MP camera) and none of the recompression.
"""

import io

from PIL import Image, ImageDraw, ImageFont, ImageOps

SHARE_EDGE = 2400  # long edge in pixels
SHARE_QUALITY = 85
MARK_HEIGHT = 0.035  # watermark text height as a share of the short edge
MARK_OPACITY = 150  # of 255


def render(source: bytes, watermark: str, artist: str) -> bytes:
    img = Image.open(io.BytesIO(source))
    img.draft("RGB", (SHARE_EDGE, SHARE_EDGE))
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((SHARE_EDGE, SHARE_EDGE), Image.Resampling.LANCZOS)
    if watermark:
        img = _stamp(img, watermark)
    exif = Image.Exif()  # fresh: drops GPS, serial numbers and everything else from the camera
    if artist:
        exif[0x013B] = artist  # Artist
        exif[0x8298] = f"© {artist}"  # Copyright
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=SHARE_QUALITY, optimize=True, exif=exif.tobytes())
    return buf.getvalue()


def _stamp(img: Image.Image, text: str) -> Image.Image:
    size = max(14, int(min(img.size) * MARK_HEIGHT))
    font = ImageFont.load_default(size=size)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    _, _, tw, th = draw.textbbox((0, 0), text, font=font)
    margin = size
    xy = (img.width - tw - margin, img.height - th - margin)
    draw.text(
        xy,
        text,
        font=font,
        fill=(255, 255, 255, MARK_OPACITY),
        stroke_width=max(1, size // 12),
        stroke_fill=(0, 0, 0, MARK_OPACITY // 2),
    )
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
