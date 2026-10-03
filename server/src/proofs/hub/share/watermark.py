"""The watermark is one PNG: yours (HUB_WATERMARK_FILE) or rendered from HUB_WATERMARK_TEXT.

The hub stamps that PNG on public downloads and serves it at /api/watermark.png, so an editor's
export watermark (RapidRAW, Lightroom...) can use the identical image.
"""

import io
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from PIL import Image, ImageDraw, ImageFont

from proofs.config import HubSettings
from proofs.hub.deps import get_settings

TEXT_HEIGHT = 160  # px; rendered once at this size, scaled down onto each photo

owner_router = APIRouter(tags=["share"])


@lru_cache
def watermark(file: Path | None, text: str) -> Image.Image | None:
    if file:
        return Image.open(file).convert("RGBA")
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


def settings_watermark(settings: HubSettings) -> Image.Image | None:
    return watermark(settings.watermark_file, settings.watermark_text)


@owner_router.get("/watermark.png", response_class=Response)
def download_watermark(settings: HubSettings = Depends(get_settings)):
    mark = settings_watermark(settings)
    if not mark:
        raise HTTPException(404, "No watermark set: HUB_WATERMARK_TEXT or HUB_WATERMARK_FILE")
    buf = io.BytesIO()
    mark.save(buf, "PNG")
    return Response(
        buf.getvalue(), media_type="image/png", headers={"Content-Disposition": 'attachment; filename="watermark.png"'}
    )
