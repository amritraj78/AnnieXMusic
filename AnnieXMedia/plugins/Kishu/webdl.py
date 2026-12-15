# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
import aiofiles
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import fetch_url_limited, redact_secrets
from config import BANNED_USERS

MAX_BODY_BYTES = 5 * 1024 * 1024  # 5 MB limit for 512MB RAM container safety


async def download_website(url: str) -> str:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    try:
        ok, status_code, final_or_err, body = await fetch_url_limited(
            url,
            max_bytes=MAX_BODY_BYTES,
            max_redirects=5,
            timeout=15.0,
            headers=headers,
        )
        if not ok:
            msg = redact_secrets(final_or_err or "Request rejected.")
            return f"❌ {msg}"
        if status_code != 200:
            return f"❌ Failed to download source code. Status code: {status_code}"
        return body.decode("utf-8", errors="replace")
    except Exception as e:
        return f"❌ An error occurred: {redact_secrets(str(e))}"


@app.on_message(filters.command("webdl") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def web_download(client: Client, message: Message):
    if len(message.command) < 2:
        return await message.reply_text(
            "❌ Please enter a valid URL.\n\nExample: <code>/webdl https://example.com</code>",
            parse_mode=ParseMode.HTML,
        )

    url = message.command[1].strip()
    if "://" not in url:
        url = f"https://{url}"
    status_msg = await message.reply_text("⏳ Downloading website source...")

    source_code = await download_website(url)

    if source_code.startswith("❌"):
        with contextlib.suppress(Exception):
            return await status_msg.edit_text(html.escape(source_code), parse_mode=ParseMode.HTML)
        return
    if not source_code.strip():
        with contextlib.suppress(Exception):
            return await status_msg.edit_text("⚠️ Website returned an empty response body.")
        return

    await asyncio.to_thread(os.makedirs, "cache", exist_ok=True)
    file_path = f"cache/webdl_{message.chat.id}_{message.id}.txt"
    try:
        async with aiofiles.open(file_path, "w", encoding="utf-8") as file:
            await file.write(source_code)

        safe_url = html.escape(url)
        await message.reply_document(
            document=file_path,
            caption=f"📄 Source code of: <code>{safe_url}</code>",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        safe_err = html.escape(redact_secrets(str(e)))
        with contextlib.suppress(Exception):
            await message.reply_text(
                f"❌ Failed to send the file: <code>{safe_err}</code>",
                parse_mode=ParseMode.HTML,
            )
    finally:
        if os.path.exists(file_path):
            try:
                await asyncio.to_thread(os.remove, file_path)
            except Exception:
                pass

    try:
        await status_msg.delete()
    except Exception:
        pass
