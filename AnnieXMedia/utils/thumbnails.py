# Authored By Certified Coders © 2025
from __future__ import annotations

import asyncio
import os
import unicodedata
from typing import TYPE_CHECKING

import aiofiles
from youtubesearchpython.aio import VideosSearch

if TYPE_CHECKING:
    from PIL import ImageFont
from config import YOUTUBE_IMG_URL
from AnnieXMedia.core.dir import CACHE_DIR
from AnnieXMedia.core.security import (
    fetch_url_limited,
    is_safe_http_url,
    safe_path_under,
    sanitize_id_token,
)


PANEL_W, PANEL_H = 763, 545
PANEL_X = (1280 - PANEL_W) // 2
PANEL_Y = 88
TRANSPARENCY = 170
INNER_OFFSET = 36

THUMB_W, THUMB_H = 542, 273
THUMB_X = PANEL_X + (PANEL_W - THUMB_W) // 2
THUMB_Y = PANEL_Y + INNER_OFFSET

TITLE_X = 377
META_X = 377
TITLE_Y = THUMB_Y + THUMB_H + 10
META_Y = TITLE_Y + 45

BAR_X, BAR_Y = 388, META_Y + 45
BAR_RED_LEN = 280
BAR_TOTAL_LEN = 480

ICONS_W, ICONS_H = 415, 45
ICONS_X = PANEL_X + (PANEL_W - ICONS_W) // 2
ICONS_Y = BAR_Y + 48

MAX_TITLE_WIDTH = 580

def trim_to_width(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> str:
    ellipsis = "…"
    if font.getlength(text) <= max_w:
        return text
    for i in range(len(text) - 1, 0, -1):
        if font.getlength(text[:i] + ellipsis) <= max_w:
            return text[:i] + ellipsis
    return ellipsis


def _process_image(thumb_path: str, cache_path: str, title: str, views: str, is_live: bool, duration_text: str):
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

    to_close = []
    try:
        with Image.open(thumb_path) as _src_img:
            base = _src_img.resize((1280, 720)).convert("RGBA")
        to_close.append(base)
        blurred = base.filter(ImageFilter.BoxBlur(10))
        to_close.append(blurred)
        bg = ImageEnhance.Brightness(blurred).enhance(0.6)
        to_close.append(bg)

        # Frosted glass panel
        panel_area = bg.crop((PANEL_X, PANEL_Y, PANEL_X + PANEL_W, PANEL_Y + PANEL_H))
        overlay = Image.new("RGBA", (PANEL_W, PANEL_H), (255, 255, 255, TRANSPARENCY))
        frosted = Image.alpha_composite(panel_area, overlay)
        mask = Image.new("L", (PANEL_W, PANEL_H), 0)
        to_close.extend([panel_area, overlay, frosted, mask])
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, PANEL_W, PANEL_H), 50, fill=255)
        bg.paste(frosted, (PANEL_X, PANEL_Y), mask)

        # Draw details
        draw = ImageDraw.Draw(bg)
        try:
            title_font = ImageFont.truetype("AnnieXMedia/assets/thumb/font2.ttf", 32)
            regular_font = ImageFont.truetype("AnnieXMedia/assets/thumb/font.ttf", 18)
        except OSError:
            title_font = regular_font = ImageFont.load_default()

        thumb = base.resize((THUMB_W, THUMB_H))
        tmask = Image.new("L", thumb.size, 0)
        to_close.extend([thumb, tmask])
        ImageDraw.Draw(tmask).rounded_rectangle((0, 0, THUMB_W, THUMB_H), 20, fill=255)
        bg.paste(thumb, (THUMB_X, THUMB_Y), tmask)

        draw.text((TITLE_X, TITLE_Y), trim_to_width(title, title_font, MAX_TITLE_WIDTH), fill="black", font=title_font)
        draw.text((META_X, META_Y), f"YouTube | {views}", fill="black", font=regular_font)

        # Progress bar
        draw.line([(BAR_X, BAR_Y), (BAR_X + BAR_RED_LEN, BAR_Y)], fill="red", width=6)
        draw.line([(BAR_X + BAR_RED_LEN, BAR_Y), (BAR_X + BAR_TOTAL_LEN, BAR_Y)], fill="gray", width=5)
        draw.ellipse([(BAR_X + BAR_RED_LEN - 7, BAR_Y - 7), (BAR_X + BAR_RED_LEN + 7, BAR_Y + 7)], fill="red")

        draw.text((BAR_X, BAR_Y + 15), "00:00", fill="black", font=regular_font)
        end_text = "Live" if is_live else duration_text
        draw.text((BAR_X + BAR_TOTAL_LEN - (90 if is_live else 60), BAR_Y + 15), end_text, fill="red" if is_live else "black", font=regular_font)

        # Icons
        icons_path = "AnnieXMedia/assets/thumb/play_icons.png"
        if os.path.isfile(icons_path):
            with Image.open(icons_path) as _ic_src:
                ic = _ic_src.resize((ICONS_W, ICONS_H)).convert("RGBA")
            r, g, b, a = ic.split()
            black_ic = Image.merge("RGBA", (r.point(lambda *_: 0), g.point(lambda *_: 0), b.point(lambda *_: 0), a))
            to_close.extend([ic, black_ic])
            bg.paste(black_ic, (ICONS_X, ICONS_Y), black_ic)

        part_path = f"{cache_path}.part.png"
        bg.save(part_path, "PNG")
        os.replace(part_path, cache_path)
    finally:
        for img in to_close:
            try:
                img.close()
            except Exception:
                pass


def _clean_thumb_title(raw_title: str) -> str:
    """Normalize track title for thumbnail rendering while preserving Hindi/Unicode combining marks."""
    cleaned = []
    for ch in str(raw_title or ""):
        cat = unicodedata.category(ch)
        if cat[0] in ("L", "N", "M") or ch in " '&-+()":
            cleaned.append(ch)
        else:
            cleaned.append(" ")
    collapsed = " ".join("".join(cleaned).split()).strip()
    if not collapsed:
        return "Track"
    return collapsed.title() if collapsed.isascii() else collapsed


async def get_thumb(videoid: str) -> str:
    safe_vid = sanitize_id_token(videoid, "track")
    cache_p = safe_path_under(CACHE_DIR, f"{safe_vid}_v4.png")
    thumb_p = safe_path_under(CACHE_DIR, f"thumb_{safe_vid}.png")
    if cache_p is None or thumb_p is None:
        return YOUTUBE_IMG_URL
    cache_path, thumb_path = str(cache_p), str(thumb_p)

    if await asyncio.to_thread(os.path.exists, cache_path):
        return cache_path

    # YouTube video data fetch
    results = VideosSearch(f"https://www.youtube.com/watch?v={safe_vid}", limit=1)
    try:
        results_data = await asyncio.wait_for(results.next(), timeout=10.0)
        result_items = (results_data or {}).get("result", []) if isinstance(results_data, dict) else []
        if not result_items or not isinstance(result_items[0], dict):
            return YOUTUBE_IMG_URL
        data = result_items[0]
        title = _clean_thumb_title(data.get("title", "Track"))
        thumbs = data.get("thumbnails") or []
        thumbnail = (
            thumbs[0].get("url", YOUTUBE_IMG_URL)
            if thumbs and isinstance(thumbs[0], dict)
            else YOUTUBE_IMG_URL
        )
        duration = data.get("duration")
        views = (data.get("viewCount") or {}).get("short", "Unknown Views")
    except Exception:
        return YOUTUBE_IMG_URL

    is_live = not duration or str(duration).strip().lower() in {"", "live", "live now"}
    duration_text = "Live" if is_live else duration or "Unknown Mins"

    if not await is_safe_http_url(thumbnail):
        thumbnail = YOUTUBE_IMG_URL

    try:
        ok, status, _, img_bytes = await fetch_url_limited(
            thumbnail,
            max_bytes=10 * 1024 * 1024,
            max_redirects=3,
            timeout=15.0,
        )
        if not ok or status != 200 or not img_bytes:
            return YOUTUBE_IMG_URL
        async with aiofiles.open(thumb_path, "wb") as f:
            await f.write(img_bytes)
    except Exception:
        return YOUTUBE_IMG_URL

    if not await asyncio.to_thread(os.path.exists, thumb_path):
        return YOUTUBE_IMG_URL

    try:
        await asyncio.to_thread(_process_image, thumb_path, cache_path, title, views, is_live, duration_text)
    except Exception:
        return YOUTUBE_IMG_URL
    finally:
        def _rm_thumb():
            try:
                if os.path.exists(thumb_path):
                    os.remove(thumb_path)
            except OSError:
                pass
        await asyncio.to_thread(_rm_thumb)

    return cache_path if os.path.exists(cache_path) else YOUTUBE_IMG_URL
