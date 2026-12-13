# Authored By Certified Coders © 2025
import contextlib
import html
import os
import re
import aiohttp
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import redact_secrets
from config import BANNED_USERS

API_KEY = os.getenv("NUMVERIFY_API_KEY", "").strip()
API_URL = "https://apilayer.net/api/validate"


@app.on_message(filters.command("phone") & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def check_phone(_, message: Message):

    if len(message.command) < 2:
        return await message.reply_text(
            "📱 <b>ᴘʟᴇᴀꜱᴇ ᴘʀᴏᴠɪᴅᴇ ᴀ ᴘʜᴏɴᴇ ɴᴜᴍʙᴇʀ.</b>\n"
            "<b>ᴜꜱᴀɢᴇ:</b> <code>/phone &lt;number&gt;</code>",
            parse_mode=ParseMode.HTML,
        )

    api_key = os.getenv("NUMVERIFY_API_KEY", API_KEY).strip()
    if not api_key:
        return await message.reply_text(
            "⚠️ Phone validation requires <code>NUMVERIFY_API_KEY</code> configured.",
            parse_mode=ParseMode.HTML,
        )

    number = " ".join(message.command[1:]).strip()
    if not re.match(r"^\+?[0-9\-\s()]{4,24}$", number):
        return await message.reply_text(
            "❌ <b>ɪɴᴠᴀʟɪᴅ ᴘʜᴏɴᴇ ɴᴜᴍʙᴇʀ ꜰᴏʀᴍᴀᴛ.</b>",
            parse_mode=ParseMode.HTML,
        )

    params = {
        "access_key": api_key,
        "number": number,
        "country_code": "",
        "format": 1
    }

    try:
        session = await get_http_session()
        async with session.get(
            API_URL, params=params, timeout=aiohttp.ClientTimeout(total=10)
        ) as response:
            if response.status != 200:
                return await message.reply_text(
                    "❌ <b>ɴᴇᴛᴡᴏʀᴋ ᴇʀʀᴏʀ. ᴀᴘɪ ɴᴏᴛ ʀᴇᴀᴄʜᴀʙʟᴇ.</b>",
                    parse_mode=ParseMode.HTML,
                )

            try:
                data = await response.json(content_type=None)
            except Exception:
                return await message.reply_text(
                    "❌ <b>Invalid response from API service.</b>",
                    parse_mode=ParseMode.HTML,
                )

            if not isinstance(data, dict) or not data.get("valid"):
                return await message.reply_text(
                    "❌ <b>ɪɴᴠᴀʟɪᴅ ᴘʜᴏɴᴇ ɴᴜᴍʙᴇʀ.</b>",
                    parse_mode=ParseMode.HTML,
                )

            result = (
                "📞 <b>ᴠᴀʟɪᴅ ᴘʜᴏɴᴇ ᴅᴇᴛᴀɪʟꜱ:</b>\n"
                f"➤ <b>ɴᴜᴍʙᴇʀ:</b> <code>{html.escape(number)}</code>\n"
                f"➤ <b>ᴄᴏᴜɴᴛʀʏ:</b> <code>{html.escape(str(data.get('country_name') or 'N/A'))} ({html.escape(str(data.get('country_code') or 'N/A'))})</code>\n"
                f"➤ <b>ʟᴏᴄᴀᴛɪᴏɴ:</b> <code>{html.escape(str(data.get('location') or 'N/A'))}</code>\n"
                f"➤ <b>ᴄᴀʀʀɪᴇʀ:</b> <code>{html.escape(str(data.get('carrier') or 'N/A'))}</code>\n"
                f"➤ <b>ᴅᴇᴠɪᴄᴇ ᴛʏᴘᴇ:</b> <code>{html.escape(str(data.get('line_type') or 'N/A'))}</code>"
            )

            return await message.reply_text(result, parse_mode=ParseMode.HTML)

    except aiohttp.ClientError as e:
        safe_err = html.escape(redact_secrets(str(e))[:200])
        with contextlib.suppress(Exception):
            return await message.reply_text(
                f"⚠️ <b>ɴᴇᴛᴡᴏʀᴋ ᴇʀʀᴏʀ:</b> <code>{safe_err}</code>",
                parse_mode=ParseMode.HTML,
            )
    except Exception as e:
        safe_err = html.escape(redact_secrets(str(e))[:200])
        with contextlib.suppress(Exception):
            return await message.reply_text(
                f"⚠️ <b>ᴜɴᴋɴᴏᴡɴ ᴇʀʀᴏʀ:</b> <code>{safe_err}</code>",
                parse_mode=ParseMode.HTML,
            )
