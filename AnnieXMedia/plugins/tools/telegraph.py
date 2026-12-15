# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import json
import os
import aiofiles
import aiohttp

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import redact_secrets
from config import BANNED_USERS


async def _stream_file(path: str, chunk_size: int = 65536):
    async with aiofiles.open(path, "rb") as f:
        while True:
            chunk = await f.read(chunk_size)
            if not chunk:
                break
            yield chunk


def _extract_uploaded_url(provider: str, text: str, data: object) -> str:
    if isinstance(data, dict):
        files = data.get("files")
        if isinstance(files, list) and files and isinstance(files[0], dict):
            url = str(files[0].get("url") or "").strip()
            if url.startswith(("http://", "https://")):
                return url
        nested = data.get("data")
        if isinstance(nested, dict):
            url = str(nested.get("url") or "").strip()
            if url.startswith(("http://", "https://")):
                return url
    raw = (text or "").strip()
    if raw.startswith(("http://", "https://")):
        return raw
    return ""


async def _post_multipart(session: aiohttp.ClientSession, url: str, field: str, path: str, extra: dict) -> tuple[bool, str]:
    filename = os.path.basename(path) or "upload.bin"
    form = aiohttp.FormData()
    form.add_field(field, _stream_file(path), filename=filename)
    for k, v in extra.items():
        form.add_field(k, v)
    async with session.post(
        url,
        data=form,
        headers={"User-Agent": "Mozilla/5.0 (compatible; AnnieXMusic/1.0)"},
        timeout=aiohttp.ClientTimeout(total=45),
    ) as resp:
        body = await resp.text()
        if resp.status == 200:
            parsed = None
            try:
                parsed = json.loads(body)
            except Exception:
                pass
            uploaded_url = _extract_uploaded_url(url, body, parsed)
            if uploaded_url:
                return True, uploaded_url
        return False, f"Error: {resp.status} - {body.strip()[:200]}"


async def upload_file(path: str):
    """Upload file via Catbox with automatic fallback hosts when datacenter IPs are blocked."""
    providers = [
        ("https://catbox.moe/user/api.php", "fileToUpload", {"reqtype": "fileupload"}),
        ("https://qu.ax/upload.php", "files[]", {}),
        ("https://uguu.se/upload", "files[]", {}),
        ("https://tmpfiles.org/api/v1/upload", "file", {}),
    ]
    last_err = "Upload failed."
    session = await get_http_session()

    for url, field, extra in providers:
        try:
            ok, result = await _post_multipart(session, url, field, path, extra)
            if ok:
                return True, result
            last_err = result
        except Exception as exc:
            last_err = str(exc)

    return False, last_err


@app.on_message(filters.command(["tgm", "tgt", "telegraph"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def telegraph_handler(_, message: Message):
    media = message.reply_to_message
    if media and getattr(media, "forum_topic_created", None):
        media = None
    file = (
        (media.photo or media.video or media.document or media.animation)
        if media
        else None
    )
    if not file:
        return await message.reply_text(
            "📎 <b>Please reply to an image/video/GIF/document to upload.</b>",
            parse_mode=ParseMode.HTML,
        )

    file_size = getattr(file, "file_size", 0) or 0
    if file_size > 100 * 1024 * 1024:
        return await message.reply_text("⚠️ <b>File too large. Max size is 100MB.</b>", parse_mode=ParseMode.HTML)

    status = await message.reply("🔄 <b>Downloading your media...</b>", parse_mode=ParseMode.HTML)

    local_path = None
    try:
        local_path = await media.download()
        if not local_path or not await asyncio.to_thread(os.path.exists, local_path):
            with contextlib.suppress(Exception):
                await status.edit("❌ <b>Failed to download media from Telegram.</b>", parse_mode=ParseMode.HTML)
            return
        if await asyncio.to_thread(os.path.getsize, local_path) > 100 * 1024 * 1024:
            with contextlib.suppress(Exception):
                await status.edit("⚠️ <b>File exceeds 100MB limit.</b>", parse_mode=ParseMode.HTML)
            return

        with contextlib.suppress(Exception):
            await status.edit("⬆️ <b>Uploading media...</b>", parse_mode=ParseMode.HTML)
        success, result = await upload_file(local_path)

        if success and isinstance(result, str) and result.startswith(("http://", "https://")):
            safe_url = html.escape(result)
            await status.edit(
                f'✅ <b>Uploaded successfully!</b>\n🔗 <a href="{safe_url}">Click to View</a>',
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("📎 Open Link", url=result)]]
                ),
            )
        else:
            safe_res = html.escape(redact_secrets(str(result)))
            await status.edit(
                f"❌ <b>Upload failed:</b>\n<code>{safe_res}</code>",
                parse_mode=ParseMode.HTML,
            )

    except Exception as e:
        safe_err = html.escape(redact_secrets(str(e)))
        with contextlib.suppress(Exception):
            await status.edit(
                f"❌ <b>Failed to process media:</b>\n<code>{safe_err}</code>",
                parse_mode=ParseMode.HTML,
            )

    finally:
        if local_path:
            with contextlib.suppress(OSError):
                await asyncio.to_thread(os.remove, local_path)
