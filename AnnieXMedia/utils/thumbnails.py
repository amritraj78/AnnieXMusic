# Authored By Certified Coders © 2025
from __future__ import annotations

import asyncio
import contextlib
import functools
import io
import os
import re
import unicodedata
import uuid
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
_THUMB_INFLIGHT: dict[str, asyncio.Future] = {}
_THUMB_LOCK = asyncio.Lock()
_YT_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")


@functools.lru_cache(maxsize=8)
def _load_font(path: str, size: int):
    from PIL import ImageFont

    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


@functools.lru_cache(maxsize=1)
def _load_play_icons():
    from PIL import Image

    icons_path = "AnnieXMedia/assets/thumb/play_icons.png"
    if not os.path.isfile(icons_path):
        return None
    with Image.open(icons_path) as _ic_src:
        ic = _ic_src.resize((ICONS_W, ICONS_H)).convert("RGBA")
    r, g, b, a = ic.split()
    return Image.merge("RGBA", (r.point(lambda *_: 0), g.point(lambda *_: 0), b.point(lambda *_: 0), a))


def trim_to_width(text: str, font: ImageFont.FreeTypeFont, max_w: int) -> str:
    ellipsis = "…"
    if font.getlength(text) <= max_w:
        return text
    for i in range(len(text) - 1, 0, -1):
        if font.getlength(text[:i] + ellipsis) <= max_w:
            return text[:i] + ellipsis
    return ellipsis


def _process_image_bytes(img_bytes: bytes, cache_path: str, title: str, views: str, is_live: bool, duration_text: str):
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    to_close = []
    part_path = f"{cache_path}.{uuid.uuid4().hex[:8]}.part.jpg"
    try:
        with Image.open(io.BytesIO(img_bytes)) as _src_img:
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
        title_font = _load_font("AnnieXMedia/assets/thumb/font2.ttf", 32)
        regular_font = _load_font("AnnieXMedia/assets/thumb/font.ttf", 18)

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
        black_ic = _load_play_icons()
        if black_ic is not None:
            bg.paste(black_ic, (ICONS_X, ICONS_Y), black_ic)

        bg.convert("RGB").save(part_path, "JPEG", quality=85, optimize=True)
        os.replace(part_path, cache_path)
    finally:
        with contextlib.suppress(OSError):
            if os.path.isfile(part_path):
                os.remove(part_path)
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
    if cache_p is None:
        return YOUTUBE_IMG_URL
    cache_path = str(cache_p)

    if await asyncio.to_thread(os.path.exists, cache_path):
        return cache_path

    existing_fut: Optional[asyncio.Future] = None
    fut: Optional[asyncio.Future] = None
    async with _THUMB_LOCK:
        if safe_vid in _THUMB_INFLIGHT:
            existing_fut = _THUMB_INFLIGHT[safe_vid]
        else:
            fut = asyncio.get_running_loop().create_future()
            _THUMB_INFLIGHT[safe_vid] = fut

    if existing_fut is not None:
        with contextlib.suppress(Exception):
            return await asyncio.shield(existing_fut)
        return YOUTUBE_IMG_URL

    final_res = YOUTUBE_IMG_URL
    try:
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

        if title and not thumbnail and _YT_ID_RE.match(safe_vid):
            thumbnail = f"https://img.youtube.com/vi/{safe_vid}/hqdefault.jpg"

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

        ok, status, _, img_bytes = await fetch_url_limited(
            thumbnail,
            max_bytes=10 * 1024 * 1024,
            max_redirects=3,
            timeout=15.0,
        )
        if not ok or status != 200 or not img_bytes:
            return YOUTUBE_IMG_URL

        await asyncio.to_thread(_process_image_bytes, img_bytes, cache_path, title, views, is_live, duration_text)
        if await asyncio.to_thread(os.path.exists, cache_path):
            final_res = cache_path
        return final_res
    except Exception:
        return YOUTUBE_IMG_URL
    finally:
        if fut is not None and not fut.done():
            fut.set_result(final_res)
        async with _THUMB_LOCK:
            _THUMB_INFLIGHT.pop(safe_vid, None)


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
        f_title = _load_font("AnnieXMedia/assets/thumb/font2.ttf", 36)
        f_sub = _load_font("AnnieXMedia/assets/thumb/font.ttf", 24)

        draw.text((90, 80), f"NOW PLAYING IN {chat_title[:24].upper()}", fill=(0, 245, 212), font=f_sub)
        draw.text((90, 790), trim_to_width(title, f_title, 540), fill=(255, 255, 255), font=f_title)
        draw.text((90, 848), f"Requested by {requester[:26]} • {duration}", fill=(205, 196, 235), font=f_sub)
        draw.rounded_rectangle([(90, 910), (630, 922)], radius=6, fill=(52, 42, 84))
        draw.rounded_rectangle([(90, 910), (390, 922)], radius=6, fill=(255, 77, 148))

        qr = qrcode.QRCode(box_size=5, border=2)
        qr.add_data(deep_link or "https://t.me")
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB").resize((176, 176))
        to_close.append(qr_img)
        canvas.paste(qr_img, (272, 985))
        draw.text((195, 1182), "Scan to join AnnieXMusic VC", fill=(255, 184, 77), font=f_sub)

        part = f"{out_path}.{uuid.uuid4().hex[:8]}.part.jpg"
        try:
            canvas.save(part, "JPEG", quality=88, optimize=True)
            os.replace(part, out_path)
            return os.path.isfile(out_path)
        finally:
            with contextlib.suppress(OSError):
                if os.path.isfile(part):
                    os.remove(part)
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
    raw_src = thumb_src if (thumb_src and await asyncio.to_thread(os.path.isfile, thumb_src)) else None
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


def _build_music_dna_card_sync(
    out_path: str,
    user_name: str,
    aura_title: str,
    aura_subtitle: str,
    accent_rgb: tuple[int, int, int],
    metrics: list[tuple[str, str]],
    top_tracks: list[str],
    dna_seed: int,
) -> bool:
    """Render a 900x520 dark Velvet Aurora Music DNA card with unique acoustic waveform."""
    import random as _rnd
    from PIL import Image, ImageDraw, ImageFont

    to_close = []
    try:
        w, h = 900, 520
        canvas = Image.new("RGB", (w, h), (10, 9, 24))
        to_close.append(canvas)
        draw = ImageDraw.Draw(canvas)

        ar, ag, ab = accent_rgb
        # Subtle layered ambient glow panels
        draw.rounded_rectangle([(20, 20), (w - 20, h - 20)], radius=28, fill=(17, 15, 38), outline=(56, 48, 96), width=2)
        draw.rounded_rectangle([(36, 36), (w - 36, 126)], radius=20, fill=(28, 22, 58), outline=(ar, ag, ab), width=2)

        f_hdr = _load_font("AnnieXMedia/assets/thumb/font2.ttf", 30)
        f_big = _load_font("AnnieXMedia/assets/thumb/font2.ttf", 24)
        f_sub = _load_font("AnnieXMedia/assets/thumb/font.ttf", 19)
        f_sm = _load_font("AnnieXMedia/assets/thumb/font.ttf", 16)

        draw.text((56, 48), f"MUSIC DNA  |  {trim_to_width(user_name.upper(), f_hdr, 460)}", fill=(255, 255, 255), font=f_hdr)
        draw.text((56, 88), trim_to_width(f"{aura_title} — {aura_subtitle}", f_sub, 760), fill=(ar, ag, ab), font=f_sub)

        # Left 2x2 stat cards
        for idx, (lbl, val) in enumerate(metrics[:4]):
            col = idx % 2
            row = idx // 2
            x0 = 40 + col * 215
            y0 = 148 + row * 94
            draw.rounded_rectangle([(x0, y0), (x0 + 200, y0 + 80)], radius=16, fill=(25, 22, 52), outline=(66, 56, 110), width=1)
            draw.text((x0 + 16, y0 + 14), trim_to_width(val, f_big, 170), fill=(0, 245, 212), font=f_big)
            draw.text((x0 + 16, y0 + 48), trim_to_width(lbl.upper(), f_sm, 170), fill=(185, 178, 218), font=f_sm)

        # Unique DNA acoustic spectrum bars on right panel
        draw.rounded_rectangle([(476, 148), (860, 322)], radius=18, fill=(22, 19, 46), outline=(ar, ag, ab), width=1)
        draw.text((494, 160), "UNIQUE SONIC SIGNATURE", fill=(215, 205, 245), font=f_sm)
        rng = _rnd.Random(dna_seed)
        bar_base_y = 298
        for b in range(28):
            bx = 496 + b * 12
            bh = rng.randint(18, 96)
            col_mix = (ar, ag, ab) if b % 2 == 0 else (0, 245, 212)
            draw.rounded_rectangle([(bx, bar_base_y - bh), (bx + 7, bar_base_y)], radius=3, fill=col_mix)

        # Top sound tracks footer
        draw.rounded_rectangle([(40, 342), (860, 484)], radius=18, fill=(22, 19, 46), outline=(58, 50, 96), width=1)
        draw.text((58, 354), "TOP SOUND SIGNATURES", fill=(255, 184, 77), font=f_sm)
        for ti, tr_name in enumerate((top_tracks or ["No group plays logged yet — jam in VC!"])[:3]):
            draw.text((58, 384 + ti * 30), trim_to_width(f"{ti + 1}. {tr_name}", f_sub, 770), fill=(240, 238, 255), font=f_sub)

        part = f"{out_path}.{uuid.uuid4().hex[:8]}.part.jpg"
        try:
            canvas.save(part, "JPEG", quality=88, optimize=True)
            os.replace(part, out_path)
            return os.path.isfile(out_path)
        finally:
            with contextlib.suppress(OSError):
                if os.path.isfile(part):
                    os.remove(part)
    finally:
        for im in to_close:
            with contextlib.suppress(Exception):
                im.close()


async def generate_music_dna_card(
    user_id: int,
    user_name: str,
    aura_title: str,
    aura_subtitle: str,
    accent_rgb: tuple[int, int, int],
    metrics: list[tuple[str, str]],
    top_tracks: list[str],
    dna_seed: int,
) -> Optional[str]:
    """Generate a temporary Music DNA card image for `/musicdna`."""
    tok = sanitize_id_token(str(user_id), "dna")
    out_p = safe_path_under(CACHE_DIR, f"dna_{tok}.jpg")
    if out_p is None:
        return None
    out_path = str(out_p)
    ok = await asyncio.to_thread(
        _build_music_dna_card_sync,
        out_path,
        str(user_name or "Listener"),
        aura_title,
        aura_subtitle,
        accent_rgb,
        metrics,
        top_tracks,
        dna_seed,
    )
    return out_path if ok else None
