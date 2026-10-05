"""The visible watermark: the owner's identity lines (hub/share/identity.py), stamped on copies.

One transparent PNG, so it scales onto a photo as a single unit. Typography: Pillow's bundled
Aileron (a Helvetica-like grotesque that needs no font file and no system fonts), letter-spaced,
with a hairline dark outline so it stays readable on a bright sky and a softly blurred shadow so it
sits on the photo rather than on top of it. Lines are centred on each other, in display form —
`example.com`, `@you` — never a scheme or a domain prefix.
"""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

TEXT_HEIGHT = 160  # px at render size; the whole mark is scaled down onto each photo
TRACKING = TEXT_HEIGHT * 0.045  # letter-spacing; tracked type reads as a credit, not as a label
STROKE = max(2, TEXT_HEIGHT // 36)  # hairline outline: legibility without looking stuck on
GAP = TEXT_HEIGHT // 6  # between lines, e.g. website above Instagram
SHADOW_OFFSET = TEXT_HEIGHT // 10  # drop shadow offset, and the blur radius scales off it
SHADOW_OPACITY = 150  # of 255; the mark itself is further faded by render.MARK_OPACITY
PAD = STROKE + SHADOW_OFFSET * 2  # keeps outline and shadow inside the canvas


def _line_width(line: str, font: ImageFont.FreeTypeFont) -> float:
    return sum(font.getlength(c) for c in line) + TRACKING * max(0, len(line) - 1)


def _draw_tracked(pen: ImageDraw.ImageDraw, xy: tuple[float, float], line: str, font) -> None:
    x, y = xy
    for char in line:
        pen.text(
            (x, y), char, font=font, fill=(255, 255, 255, 255), stroke_width=STROKE, stroke_fill=(0, 0, 0, 120)
        )
        x += font.getlength(char) + TRACKING


@lru_cache
def watermark(lines: tuple[str, ...]) -> Image.Image | None:
    """The mark as one transparent PNG, or None when there is nothing to say."""
    lines = tuple(line for line in lines if line.strip())
    if not lines:
        return None
    font = ImageFont.load_default(size=TEXT_HEIGHT)
    ascent, descent = font.getmetrics()
    line_height = ascent + descent
    widths = [_line_width(line, font) for line in lines]
    width = int(max(widths)) + PAD * 2
    height = line_height * len(lines) + GAP * (len(lines) - 1) + PAD * 2

    text = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pen = ImageDraw.Draw(text)
    y = float(PAD)
    for line, line_width in zip(lines, widths, strict=True):
        _draw_tracked(pen, (width - PAD - line_width, y), line, font)  # right-aligned block
        y += line_height + GAP

    shadow = Image.new("RGBA", text.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, SHADOW_OPACITY), (SHADOW_OFFSET, SHADOW_OFFSET), text.getchannel("A"))
    shadow = shadow.filter(ImageFilter.GaussianBlur(SHADOW_OFFSET * 0.7))
    return Image.alpha_composite(shadow, text)