# Authored By Certified Coders © 2025
from __future__ import annotations

import asyncio
import os
import re
import unicodedata
from typing import Optional, TYPE_CHECKING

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
        blurred = base.resize((640, 360)).filter(ImageFilter.BoxBlur(6)).resize((1280, 720))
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

        part_path = f"{cache_path}.part.jpg"
        bg.convert("RGB").save(part_path, "JPEG", quality=85, optimize=True)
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


async def get_thumb(videoid: str, meta: Optional[dict] = None) -> str:
    safe_vid = sanitize_id_token(videoid, "track")
    cache_p = safe_path_under(CACHE_DIR, f"{safe_vid}_v5.jpg")
    thumb_p = safe_path_under(CACHE_DIR, f"thumb_{safe_vid}.jpg")
    if cache_p is None or thumb_p is None:
        return YOUTUBE_IMG_URL
    cache_path, thumb_path = str(cache_p), str(thumb_p)

    if await asyncio.to_thread(os.path.exists, cache_path):
        return cache_path

    # Use pre-resolved track metadata when passed to avoid redundant VideosSearch calls
    title = ""
    thumbnail = ""
    duration = ""
    views = "YouTube VC"
    if isinstance(meta, dict):
        title = _clean_thumb_title(str(meta.get("title") or "")) if meta.get("title") else ""
        thumbnail = str(meta.get("thumb") or "").split("?")[0]
        duration = str(meta.get("duration") or "")
        if meta.get("views"):
            views = str(meta.get("views"))

    if not thumbnail or not title:
        results = VideosSearch(f"https://www.youtube.com/watch?v={safe_vid}", limit=1)
        try:
            results_data = await asyncio.wait_for(results.next(), timeout=10.0)
            result_items = (results_data or {}).get("result", []) if isinstance(results_data, dict) else []
            if not result_items or not isinstance(result_items[0], dict):
                return YOUTUBE_IMG_URL
            data = result_items[0]
            title = title or _clean_thumb_title(data.get("title", "Track"))
            thumbs = data.get("thumbnails") or []
            if not thumbnail:
                thumbnail = (
                    thumbs[0].get("url", YOUTUBE_IMG_URL)
                    if thumbs and isinstance(thumbs[0], dict)
                    else YOUTUBE_IMG_URL
                )
            duration = duration or data.get("duration")
            views = (data.get("viewCount") or {}).get("short", "Unknown Views")
        except Exception:
            if not title:
                return YOUTUBE_IMG_URL
            thumbnail = thumbnail or f"https://img.youtube.com/vi/{safe_vid}/hqdefault.jpg"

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


def _build_story_card_sync(
    out_path: str, thumb_src: Optional[str], title: str, requester: str, duration: str, chat_title: str, deep_link: str
) -> bool:
    """Render a 720x1280 9:16 Velvet Aurora Story Card with embedded QR code."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    import qrcode

    to_close = []
    try:
        canvas = Image.new("RGB", (720, 1280), (10, 8, 22))
        to_close.append(canvas)
        if thumb_src and os.path.isfile(thumb_src):
            with Image.open(thumb_src) as src:
                bg = src.convert("RGB").resize((720, 1280)).filter(ImageFilter.BoxBlur(14))
                cover = src.convert("RGB").resize((540, 540))
            to_close.extend([bg, cover])
            dark = Image.new("RGB", (720, 1280), (9, 7, 20))
            to_close.append(dark)
            canvas = Image.blend(bg, dark, 0.62)
            to_close.append(canvas)
            canvas.paste(cover, (90, 210))

        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle([(86, 206), (634, 754)], radius=24, outline=(255, 77, 148), width=4)
        try:
            f_title = ImageFont.truetype("AnnieXMedia/assets/thumb/font2.ttf", 36)
            f_sub = ImageFont.truetype("AnnieXMedia/assets/thumb/font.ttf", 24)
        except OSError:
            f_title = f_sub = ImageFont.load_default()

        draw.text((90, 80), f"NOW PLAYING IN {chat_title[:24].upper()}", fill=(0, 245, 212), font=f_sub)
        draw.text((90, 790), trim_to_width(title, f_title, 540), fill=(255, 255, 255), font=f_title)
        draw.text((90, 848), f"Requested by {requester[:26]} • {duration}", fill=(205, 196, 235), font=f_sub)
        draw.rounded_rectangle([(90, 910), (630, 922)], radius=6, fill=(52, 42, 84))
        draw.rounded_rectangle([(90, 910), (390, 922)], radius=6, fill=(255, 77, 148))

        qr = qrcode.QRCode(box_size=5, border=2)
        qr.add_data(deep_link)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB").resize((176, 176))
        to_close.append(qr_img)
        canvas.paste(qr_img, (272, 985))
        draw.text((195, 1182), "Scan to join AnnieXMusic VC", fill=(255, 184, 77), font=f_sub)

        part = f"{out_path}.part.jpg"
        canvas.save(part, "JPEG", quality=88, optimize=True)
        os.replace(part, out_path)
        return os.path.isfile(out_path)
    finally:
        for im in to_close:
            with contextlib.suppress(Exception):
                im.close()


async def generate_story_card(track: dict, chat_title: str, deep_link: str) -> Optional[str]:
    """Generate a temporary 9:16 portrait Neon Story Card for `/npcard`."""
    vidid = sanitize_id_token(str((track or {}).get("vidid") or "story"), "story")
    out_p = safe_path_under(CACHE_DIR, f"story_{vidid}.jpg")
    if out_p is None:
        return None
    out_path = str(out_p)
    thumb_src = await get_thumb(vidid, meta={"title": track.get("title"), "duration": track.get("dur")})
    raw_src = thumb_src if (thumb_src and os.path.isfile(thumb_src)) else None
    clean_req = " ".join(re.sub(r"<[^>]+>", "", str(track.get("by") or "Listener")).split())
    ok = await asyncio.to_thread(
        _build_story_card_sync,
        out_path,
        raw_src,
        _clean_thumb_title(str(track.get("title") or "Unknown Track")),
        clean_req,
        str(track.get("dur") or "0:00"),
        str(chat_title or "Voice Chat"),
        deep_link,
    )
    return out_path if ok else None
