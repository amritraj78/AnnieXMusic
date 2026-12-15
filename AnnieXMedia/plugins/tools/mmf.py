# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
import textwrap
import uuid
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

_MMF_SEM = asyncio.Semaphore(3)
_MAX_IMAGE_PIXELS = 25_000_000


def _draw_outlined_text(draw, xy, text: str, font) -> None:
    x, y = xy
    for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
        draw.text(xy=(x + dx, y + dy), text=text, font=font, fill=(0, 0, 0))
    draw.text(xy=(x, y), text=text, font=font, fill=(255, 255, 255))


def _sync_drawText(image_path: str, text: str, output_file: str) -> str:
    from PIL import Image, ImageDraw, ImageFont

    img = None
    try:
        try:
            with Image.open(image_path) as orig:
                if (orig.width * orig.height) > _MAX_IMAGE_PIXELS:
                    raise ValueError("Image resolution exceeds 25MP safety limit.")
                img = orig.convert("RGBA")
        finally:
            if os.path.exists(image_path):
                os.remove(image_path)

        i_width, i_height = img.size
        fnt = "arial.ttf" if os.name == "nt" else "./AnnieXMedia/assets/default.ttf"
        try:
            m_font = ImageFont.truetype(fnt, max(12, int((70 / 640) * i_width)))
        except Exception:
            m_font = ImageFont.load_default()

        if ";" in text:
            upper_text, lower_text = text.split(";", 1)
        else:
            upper_text, lower_text = text, ""

        draw = ImageDraw.Draw(img)
        pad = 5

        if upper_text:
            current_y = int((10 / 640) * i_width)
            for u_text in textwrap.wrap(upper_text, width=15):
                uwl, uht, uwr, uhb = m_font.getbbox(u_text)
                u_width, u_height = uwr - uwl, uhb - uht
                _draw_outlined_text(draw, ((i_width - u_width) / 2, current_y), u_text, m_font)
                current_y += u_height + pad

        if lower_text:
            wrapped = textwrap.wrap(lower_text, width=15)
            line_metrics = []
            for l_text in wrapped:
                uwl, uht, uwr, uhb = m_font.getbbox(l_text)
                line_metrics.append((l_text, uwr - uwl, uhb - uht))
            total_h = sum(h for _, _, h in line_metrics) + pad * max(0, len(line_metrics) - 1)
            margin_bottom = int((20 / 640) * i_width)
            current_y = max(0, i_height - total_h - margin_bottom)
            for l_text, u_width, u_height in line_metrics:
                _draw_outlined_text(draw, ((i_width - u_width) / 2, current_y), l_text, m_font)
                current_y += u_height + pad

        img.save(output_file, "webp")
        return output_file
    finally:
        if img is not None:
            img.close()


_MAX_MEDIA_BYTES = 20 * 1024 * 1024


def _cleanup_paths(*paths: str | None) -> None:
    for path in paths:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass


@app.on_message(filters.command("mmf") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def mmf(_, message: Message):
    chat_id = message.chat.id
    reply_message = message.reply_to_message

    raw_cmd_text = (message.text or message.caption or "")
    if not raw_cmd_text or len(raw_cmd_text.split()) < 2:
        await message.reply_text("<b>Give me text after /mmf to memify.</b>", parse_mode=ParseMode.HTML)
        return

    if not reply_message:
        await message.reply_text("❌ <b>Please reply to an image or sticker to memify.</b>", parse_mode=ParseMode.HTML)
        return

    if reply_message.sticker:
        if reply_message.sticker.is_animated or reply_message.sticker.is_video:
            return await message.reply_text("❌ <b>Animated and video stickers are not supported.</b>", parse_mode=ParseMode.HTML)
        if (reply_message.sticker.file_size or 0) > _MAX_MEDIA_BYTES:
            return await message.reply_text("❌ <b>Sticker size exceeds 20MB limit.</b>", parse_mode=ParseMode.HTML)
    elif reply_message.photo:
        if (reply_message.photo.file_size or 0) > _MAX_MEDIA_BYTES:
            return await message.reply_text("❌ <b>Image size exceeds 20MB limit.</b>", parse_mode=ParseMode.HTML)
    elif reply_message.document:
        mime = (reply_message.document.mime_type or "").lower()
        if not mime.startswith("image/"):
            return await message.reply_text("❌ <b>Please reply to an image or static sticker to memify.</b>", parse_mode=ParseMode.HTML)
        if (reply_message.document.file_size or 0) > _MAX_MEDIA_BYTES:
            return await message.reply_text("❌ <b>Image size exceeds 20MB limit.</b>", parse_mode=ParseMode.HTML)
    else:
        return await message.reply_text("❌ <b>Please reply to an image or static sticker to memify.</b>", parse_mode=ParseMode.HTML)

    msg = await message.reply_text("❄️")
    text = raw_cmd_text.split(None, 1)[1][:300]
    file = None
    output_file = None
    try:
        file = await app.download_media(reply_message)
        too_big = await asyncio.to_thread(
            lambda p: not p or (os.path.exists(p) and os.path.getsize(p) > _MAX_MEDIA_BYTES),
            file,
        )
        if too_big:
            with contextlib.suppress(Exception):
                await msg.edit("❌ <b>Could not download image or file exceeds 20MB.</b>", parse_mode=ParseMode.HTML)
            return

        output_file = f"cache/memify_{chat_id}_{message.id}_{uuid.uuid4().hex[:6]}.webp"
        async with _MMF_SEM:
            await asyncio.to_thread(os.makedirs, "cache", exist_ok=True)
            await asyncio.to_thread(_sync_drawText, file, text, output_file)
        await app.send_document(chat_id, document=output_file)
        with contextlib.suppress(Exception):
            await msg.delete()
    except Exception as e:
        with contextlib.suppress(Exception):
            await msg.edit(
                f"❌ Failed to memify.\nError: <code>{html.escape(str(e))}</code>",
                parse_mode=ParseMode.HTML,
            )
    finally:
        await asyncio.to_thread(_cleanup_paths, file, output_file)
