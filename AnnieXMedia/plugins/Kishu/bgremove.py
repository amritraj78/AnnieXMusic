# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
import uuid
import aiofiles
import aiohttp
from pyrogram import filters
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

API_KEY = os.getenv("REMOVE_BG_API_KEY", "").strip()
_MAX_IMAGE_BYTES = 20 * 1024 * 1024


async def remove_background(image_path: str) -> tuple:
    api_key = os.getenv("REMOVE_BG_API_KEY", API_KEY).strip()
    if not api_key:
        return False, {"title": "Configuration Required", "errors": [{"detail": "REMOVE_BG_API_KEY is not set."}]}
    headers = {"X-API-Key": api_key}
    try:
        async with aiofiles.open(image_path, "rb") as img:
            raw_bytes = await img.read(_MAX_IMAGE_BYTES + 1)
        if len(raw_bytes) > _MAX_IMAGE_BYTES:
            return False, {"title": "File Too Large", "errors": [{"detail": "Image exceeds 20 MB limit."}]}

        form = aiohttp.FormData()
        form.add_field("image_file", raw_bytes, filename=os.path.basename(image_path))

        session = await get_http_session()
        async with session.post(
            "https://api.remove.bg/v1.0/removebg",
            headers=headers,
            data=form,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            if "image" not in response.headers.get("content-type", ""):
                try:
                    return False, await response.json()
                except Exception:
                    return False, {"title": f"HTTP {response.status}", "errors": [{"detail": "Unexpected response"}]}

            chunks = []
            total = 0
            async for chunk in response.content.iter_chunked(65536):
                total += len(chunk)
                if total > _MAX_IMAGE_BYTES:
                    return False, {"title": "Output Too Large", "errors": [{"detail": "Result exceeds 20 MB."}]}
                chunks.append(chunk)
            body = b"".join(chunks)

            await asyncio.to_thread(os.makedirs, "downloads", exist_ok=True)
            output_filename = f"downloads/no_bg_{uuid.uuid4().hex[:8]}.png"
            async with aiofiles.open(output_filename, "wb") as out_file:
                await out_file.write(body)
            return True, output_filename

    except Exception as e:
        return False, {"title": "Unknown Error", "errors": [{"detail": redact_secrets(str(e))}]}


@app.on_message(filters.command("rmbg") & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def remove_bg_command(client, message):
    replied = message.reply_to_message
    if not replied or not replied.photo:
        return await message.reply("Please reply to a photo to remove its background.")
    if (getattr(replied.photo, "file_size", 0) or 0) > _MAX_IMAGE_BYTES:
        return await message.reply("❌ Image exceeds 20 MB limit.")

    status = await message.reply("🖌️ Processing your image...")
    downloaded_photo = None
    result = None
    try:
        in_path = f"downloads/rmbg_in_{uuid.uuid4().hex[:8]}.jpg"
        downloaded_photo = await client.download_media(replied, file_name=in_path)
        if not downloaded_photo:
            return await status.edit("❌ Failed to download the image.")
        success, result = await remove_background(downloaded_photo)

        if not success:
            title = str(result.get("title", "Error") if isinstance(result, dict) else "Error")
            errors = result.get("errors") if isinstance(result, dict) else None
            first = errors[0] if isinstance(errors, list) and errors else {}
            detail = first.get("detail", str(result)) if isinstance(first, dict) else str(first)
            return await status.edit(
                f"⚠️ <b>ERROR:</b> {html.escape(redact_secrets(title)[:120])}\n"
                f"<code>{html.escape(redact_secrets(str(detail))[:500])}</code>",
                parse_mode=ParseMode.HTML,
            )

        await message.reply_photo(photo=result, caption="✅ Here's your image without background.")
        await message.reply_document(document=result)
        with contextlib.suppress(Exception):
            await status.delete()

    except Exception as e:
        safe_err = html.escape(redact_secrets(str(e))[:500])
        with contextlib.suppress(Exception):
            await status.edit(
                f"❌ Failed to process the image.\nError: <code>{safe_err}</code>",
                parse_mode=ParseMode.HTML,
            )
    finally:
        for p in (downloaded_photo, result):
            if p and isinstance(p, str) and os.path.exists(p):
                try:
                    await asyncio.to_thread(os.remove, p)
                except Exception:
                    pass
