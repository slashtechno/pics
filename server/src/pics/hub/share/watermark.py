"""The watermark is one PNG, rendered from HUB_WATERMARK_TEXT.

The hub stamps it on public downloads; the settings page shows what it looks like.
"""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from pics.config import HubSettings

TEXT_HEIGHT = 160  # px; rendered once at this size, scaled down onto each photo

@lru_cache
def watermark(text: str) -> Image.Image | None:
    if not text:
        return None
    font = ImageFont.load_default(size=TEXT_HEIGHT)
    stroke = TEXT_HEIGHT // 12
    _, _, w, h = ImageDraw.Draw(Image.new("RGBA", (1, 1))).textbbox((0, 0), text, font=font, stroke_width=stroke)
    img = Image.new("RGBA", (w + stroke * 2, h + stroke * 2), (0, 0, 0, 0))
    ImageDraw.Draw(img).text(
        (stroke, stroke), text, font=font, fill=(255, 255, 255, 255), stroke_width=stroke, stroke_fill=(0, 0, 0, 160)
    )
    return img


def settings_watermark(settings: HubSettings, text_override: str | None = None) -> Image.Image | None:
    """`text_override` is the runtime value from the web settings (an explicit '' means no text);
    None falls back to the config."""
    return watermark(text_override if text_override is not None else settings.watermark_text)
