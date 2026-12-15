# Authored By Certified Coders © 2025
import os
import asyncio
import contextlib
import html
import subprocess
from pyrogram import filters
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

_LOGGER = LOGGER(__name__)
_MAX_STICKER_BYTES = 20 * 1024 * 1024
_MAX_IMAGE_PIXELS = 25_000_000


def _cleanup_tiny(*paths: str | None) -> None:
    for path in paths:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass


def _process_tiny_image(ik: str, base_bg_path: str, out_file: str) -> bool:
    from PIL import Image

    fil = None
    im1 = None
    im = None
    k = None
    back_im = None
    try:
        with Image.open(base_bg_path) as im1_orig:
            im1 = im1_orig.convert("RGBA")

        if ik.lower().endswith((".gif", ".mp4", ".webm")):
            fil = out_file + ".tmp.png"
            proc = subprocess.run(
                ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", ik, "-vframes", "1", fil],
                capture_output=True,
                timeout=15,
            )
            if proc.returncode != 0 or not os.path.exists(fil):
                return False
            with Image.open(fil) as frame_orig:
                im = frame_orig.convert("RGBA")
        else:
            with Image.open(ik) as img_orig:
                if (img_orig.width * img_orig.height) > _MAX_IMAGE_PIXELS:
                    return False
                im = img_orig.convert("RGBA")

        if (im.width * im.height) > _MAX_IMAGE_PIXELS:
            return False

        z, d = im.size
        if z == d:
            xxx, yyy = 200, 200
        else:
            t = max(z + d, 1)
            a = z / t
            b = d / t
            aa = (a * 100) - 50
            bb = (b * 100) - 50
            xxx = max(50, int(200 + 5 * aa))
            yyy = max(50, int(200 + 5 * bb))

        k = im.resize((xxx, yyy), Image.Resampling.LANCZOS)
        back_im = im1.copy()
        back_im.paste(k, (150, 0), k if k.mode == "RGBA" else None)
        back_im.save(out_file, "WEBP", quality=95)
        return True
    except Exception as e:
        _LOGGER.warning("[Tiny Error] %s", e)
        return False
    finally:
        for obj in (im1, im, k, back_im):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
        if fil and os.path.exists(fil):
            try:
                os.remove(fil)
            except Exception:
                pass


@app.on_message(filters.command("tiny") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def tiny_sticker(client, message):
    reply = message.reply_to_message
    if reply and getattr(reply, "forum_topic_created", None):
        reply = None
    if not (reply and reply.sticker):
        return await message.reply("Please reply to a sticker")
    if reply.sticker.is_animated:
        return await message.reply("❌ Animated .tgs stickers are not supported.")
    if (reply.sticker.file_size or 0) > _MAX_STICKER_BYTES:
        return await message.reply("❌ Sticker exceeds 20MB limit.")

    kontol = await message.reply("Processing please wait...")
    await asyncio.to_thread(os.makedirs, "cache", exist_ok=True)
    ik = None
    out_file = f"cache/tiny_{message.chat.id}_{message.id}.webp"

    try:
        ik = await app.download_media(reply)
        if not ik or not os.path.exists(ik):
            return await kontol.edit_text("❌ Failed to download sticker.")
        if os.path.getsize(ik) > _MAX_STICKER_BYTES:
            return await kontol.edit_text("❌ Sticker exceeds 20MB limit.")

        base_png = "AnnieXMedia/assets/tiny.png"
        if not os.path.exists(base_png):
            return await kontol.edit_text("❌ Base asset missing.")

        success = await asyncio.to_thread(_process_tiny_image, ik, base_png, out_file)
        if success and os.path.exists(out_file):
            await app.send_document(message.chat.id, out_file, reply_to_message_id=message.id)
            with contextlib.suppress(Exception):
                await kontol.delete()
        else:
            with contextlib.suppress(Exception):
                await kontol.edit_text("❌ Failed to process sticker.")

    except Exception as e:
        with contextlib.suppress(Exception):
            await kontol.edit_text(
                f"❌ Error: <code>{html.escape(str(e))}</code>",
                parse_mode=ParseMode.HTML,
            )

    finally:
        await asyncio.to_thread(_cleanup_tiny, ik, out_file)
