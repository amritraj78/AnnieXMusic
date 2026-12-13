# Authored By Certified Coders © 2025
"""Owner-only commands to update, inspect, and persist YouTube cookies without redeploying."""
import contextlib
import html
import os
import tempfile

import aiofiles

from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.security import fetch_url_limited, redact_secrets
from AnnieXMedia.utils.cookie_handler import (
    COOKIE_PATH,
    clear_persistent_cookies,
    get_valid_cookie_file,
    load_cookies_from_db,
    resolve_raw_cookie_url,
    save_cookies_persistent,
)
from AnnieXMedia.utils.downloader import get_yt_bot_cooldown_sec
from AnnieXMedia.utils.errors import capture_err
from config import OWNER_ID


@app.on_message(
    filters.command("setcookies")
    & filters.user(OWNER_ID)
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cmd_setcookies(_: Client, message: Message):
    """Persist Netscape cookies from a replied document or URL into MongoDB + local disk."""
    reply = message.reply_to_message
    arg = message.command[1].strip() if len(message.command or []) > 1 else ""
    raw_text = ""
    source = "bot_cmd"

    if reply and getattr(reply, "document", None):
        doc = reply.document
        if int(getattr(doc, "file_size", 0) or 0) > 512 * 1024:
            return await message.reply_text("❌ <b>ᴄᴏᴏᴋɪᴇ ғɪʟᴇ ᴍᴜsᴛ ʙᴇ ᴜɴᴅᴇʀ 512ᴋʙ.</b>", parse_mode=ParseMode.HTML)
        status = await message.reply_text("🍪 <b>ᴠᴀʟɪᴅᴀᴛɪɴɢ &amp; sᴀᴠɪɴɢ ᴄᴏᴏᴋɪᴇs...</b>", parse_mode=ParseMode.HTML)
        with tempfile.TemporaryDirectory(prefix="ck_") as tmp:
            dl = await app.download_media(doc.file_id, file_name=os.path.join(tmp, "cookies.txt"))
            if not dl or not os.path.isfile(dl):
                return await status.edit_text("❌ <b>ғᴀɪʟᴇᴅ ᴛᴏ ᴅᴏᴡɴʟᴏᴀᴅ ᴄᴏᴏᴋɪᴇ ғɪʟᴇ.</b>", parse_mode=ParseMode.HTML)
            async with aiofiles.open(dl, encoding="utf-8", errors="replace") as fp:
                raw_text = await fp.read()
        source = "tg_document"
    elif arg.startswith(("http://", "https://")):
        status = await message.reply_text("🍪 <b>ғᴇᴛᴄʜɪɴɢ &amp; ᴠᴀʟɪᴅᴀᴛɪɴɢ ᴄᴏᴏᴋɪᴇ ᴜʀʟ...</b>", parse_mode=ParseMode.HTML)
        raw_url = resolve_raw_cookie_url(arg)
        ok, code, err_or_url, body = await fetch_url_limited(raw_url, max_bytes=512 * 1024, max_redirects=4, timeout=15.0)
        if not ok or code >= 400:
            return await status.edit_text(
                f"❌ <b>ғᴀɪʟᴇᴅ ᴛᴏ ғᴇᴛᴄʜ ᴄᴏᴏᴋɪᴇs :</b> <code>{html.escape(redact_secrets(str(err_or_url)))}</code> (ʜᴛᴛᴘ {code})",
                parse_mode=ParseMode.HTML,
            )
        raw_text = body.decode("utf-8", errors="replace")
        source = "bot_url"
    else:
        return await message.reply_text(
            "🍪 <b>ᴜsᴀɢᴇ :</b>\n"
            "• ʀᴇᴘʟʏ ᴛᴏ ᴀ ɴᴇᴛsᴄᴀᴘᴇ <code>cookies.txt</code> ғɪʟᴇ ᴡɪᴛʜ <code>/setcookies</code>\n"
            "• ᴏʀ <code>/setcookies https://pastebin.com/...</code>",
            parse_mode=ParseMode.HTML,
        )

    try:
        meta = await save_cookies_persistent(raw_text, source=source)
    except Exception as exc:
        return await status.edit_text(
            f"❌ <b>ɪɴᴠᴀʟɪᴅ ᴄᴏᴏᴋɪᴇs :</b> <code>{html.escape(redact_secrets(str(exc)))}</code>",
            parse_mode=ParseMode.HTML,
        )

    domains = ", ".join(meta.get("domains") or []) or "ɴᴏɴᴇ"
    await status.edit_text(
        "✅ <b>ʏᴏᴜᴛᴜʙᴇ ᴄᴏᴏᴋɪᴇs ᴜᴘᴅᴀᴛᴇᴅ &amp; ᴘᴇʀsɪsᴛᴇᴅ!</b>\n\n"
        f"• <b>ᴄᴏᴏᴋɪᴇ ʀᴏᴡs :</b> <code>{meta['rows']}</code> (ʏᴛ/ɢᴏᴏɢʟᴇ : <code>{meta['youtube_rows']}</code>)\n"
        f"• <b>ᴍᴏɴɢᴏᴅʙ ᴘᴇʀsɪsᴛᴇɴᴄᴇ :</b> <code>{'✅ sᴀᴠᴇᴅ' if meta.get('db_saved') else '⚠️ ʟᴏᴄᴀʟ ᴏɴʟʏ'}</code>\n"
        f"• <b>ᴅᴏᴍᴀɪɴs :</b> <code>{html.escape(domains)}</code>\n"
        "• <b>ʏᴛ ʙᴏᴛ ᴄᴏᴏʟᴅᴏᴡɴ :</b> <code>ʀᴇsᴇᴛ (0s)</code>",
        parse_mode=ParseMode.HTML,
    )


@app.on_message(
    filters.command("cookiestatus")
    & filters.user(OWNER_ID)
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cmd_cookiestatus(_: Client, message: Message):
    """Display active cookie validity, Mongo persistence, and YouTube shield cooldown."""
    local_ok = bool(get_valid_cookie_file())
    if not local_ok:
        with contextlib.suppress(Exception):
            local_ok = bool(await load_cookies_from_db())
    db_doc = None
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.mongo import mongodb

        db_doc = await mongodb.bot_cookies.find_one(
            {"_id": "youtube_cookies"},
            projection={"rows": 1, "youtube_rows": 1, "source": 1, "updated_at": 1},
        )
    cd = get_yt_bot_cooldown_sec()
    await message.reply_text(
        "🍪 <b>ᴄᴏᴏᴋɪᴇ &amp; ʏᴏᴜᴛᴜʙᴇ sᴛᴀᴛᴜs</b>\n\n"
        f"• <b>ʟᴏᴄᴀʟ ᴄᴏᴏᴋɪᴇ ғɪʟᴇ :</b> <code>{'✅ ᴀᴄᴛɪᴠᴇ' if local_ok else '⛔ ɴᴏᴛ sᴇᴛ'}</code> (<code>{COOKIE_PATH}</code>)\n"
        f"• <b>ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ :</b> <code>{'✅ sᴛᴏʀᴇᴅ' if db_doc else '⛔ ɴᴏɴᴇ'}</code>"
        + (
            f" (<code>{db_doc.get('rows', 0)}</code> ʀᴏᴡs, sᴏᴜʀᴄᴇ : <code>{html.escape(str(db_doc.get('source', 'db')))}</code>)"
            if db_doc
            else ""
        )
        + f"\n• <b>ʏᴛ ғᴀʟʟʙᴀᴄᴋ ᴄᴏᴏʟᴅᴏᴡɴ :</b> <code>{cd}s</code>",
        parse_mode=ParseMode.HTML,
    )


@app.on_message(
    filters.command("clearcookies")
    & filters.user(OWNER_ID)
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cmd_clearcookies(_: Client, message: Message):
    removed = await clear_persistent_cookies()
    await message.reply_text(
        f"🧹 <b>ᴄᴏᴏᴋɪᴇs {'ᴄʟᴇᴀʀᴇᴅ' if removed else 'ᴀʟʀᴇᴀᴅʏ ᴇᴍᴘᴛʏ'}.</b>",
        parse_mode=ParseMode.HTML,
    )
