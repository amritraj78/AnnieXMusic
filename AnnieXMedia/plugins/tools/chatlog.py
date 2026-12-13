# Authored By Certified Coders © 2025
import asyncio
import html
import random
import urllib.parse
from pyrogram import filters, errors, types
from pyrogram.enums import ParseMode
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup
from typing import Optional

from config import BOT_USERNAME, LOGGER_ID
from AnnieXMedia import app
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.database import add_served_chat
from AnnieXMedia.utils.errors import capture_err

_LOGGER = LOGGER(__name__)

BOT_INFO: Optional[types.User] = None
BOT_ID: Optional[int] = None

PHOTOS = [
    "https://telegra.ph/file/3c9c23857075dcaea5892.jpg",
    "https://telegra.ph/file/f4e58cd6133a033ecd749.jpg",
    "https://telegra.ph/file/e4645653125f3fbe0ad70.jpg",
    "https://telegra.ph/file/cd205021bf40f44ad78e4.jpg",
    "https://telegra.ph/file/05144a16d058f9a7401e5.jpg",
]

def _is_valid_url(url: Optional[str]) -> bool:
    if not url:
        return False
    try:
        parsed = urllib.parse.urlparse(url.strip())
        return parsed.scheme in ("http", "https", "tg") and (parsed.netloc or parsed.path)
    except Exception:
        return False

async def _ensure_bot_info() -> None:
    global BOT_INFO, BOT_ID
    if BOT_INFO is None:
        try:
            BOT_INFO = await app.get_me()
            BOT_ID = BOT_INFO.id
        except Exception as e:
            _LOGGER.warning("Failed to get bot info: %s", e)

async def safe_send_photo(chat_id, photo, caption, reply_markup=None, max_retries=3):
    safe_caption = caption or ""
    for attempt in range(max_retries):
        try:
            return await app.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=safe_caption,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup
            )
        except errors.FloodWait as e:
            await asyncio.sleep(min(int(e.value), 60) + 1)
        except errors.ButtonUrlInvalid:
            return await app.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=safe_caption,
                parse_mode=ParseMode.HTML,
            )
        except Exception as e:
            if attempt == max_retries - 1:
                _LOGGER.warning("Failed to send photo after %s attempts: %s", max_retries, e)
                raise
            await asyncio.sleep(1)

@app.on_message(filters.new_chat_members)
@capture_err
async def join_watcher(_, message: Message):
    try:
        await _ensure_bot_info()
        if BOT_INFO is None or BOT_ID is None:
            return
        if not message.new_chat_members or not any(m.id == BOT_ID for m in message.new_chat_members):
            return

        chat = message.chat

        async def _safe_add():
            try:
                await add_served_chat(chat.id)
            except Exception:
                pass

        async def _safe_invite():
            try:
                return await app.export_chat_invite_link(chat.id)
            except Exception:
                return None

        async def _safe_count():
            try:
                return await app.get_chat_members_count(chat.id)
            except errors.FloodWait as fw:
                await asyncio.sleep(min(int(fw.value), 60) + 1)
                try:
                    return await app.get_chat_members_count(chat.id)
                except Exception:
                    return "?"
            except Exception:
                return "?"

        _, invite_link, member_count = await asyncio.gather(
            _safe_add(),
            _safe_invite(),
            _safe_count(),
        )

        for member in message.new_chat_members:
            if member.id != BOT_ID:
                continue

            safe_title = html.escape((chat.title or "Unknown")[:150])
            chat_user = f"@{html.escape(chat.username)}" if chat.username else "Private"
            link_html = (
                f'<a href="{html.escape(invite_link)}">ᴄʟɪᴄᴋ ʜᴇʀᴇ</a>'
                if _is_valid_url(invite_link)
                else "Unavailable"
            )
            caption = (
                "📝 <b>ᴍᴜsɪᴄ ʙᴏᴛ ᴀᴅᴅᴇᴅ ɪɴ ᴀ ɴᴇᴡ ɢʀᴏᴜᴘ</b>\n\n"
                "❅─────✧❅✦❅✧─────❅\n\n"
                f"📌 <b>ᴄʜᴀᴛ ɴᴀᴍᴇ:</b> <code>{safe_title}</code>\n"
                f"🍂 <b>ᴄʜᴀᴛ ɪᴅ:</b> <code>{chat.id}</code>\n"
                f"🔐 <b>ᴄʜᴀᴛ ᴜsᴇʀɴᴀᴍᴇ:</b> {chat_user}\n"
                f"🛰 <b>ᴄʜᴀᴛ ʟɪɴᴋ:</b> {link_html}\n"
                f"📈 <b>ɢʀᴏᴜᴘ ᴍᴇᴍʙᴇʀs:</b> <code>{member_count}</code>\n"
                f"🤔 <b>ᴀᴅᴅᴇᴅ ʙʏ:</b> {message.from_user.mention if message.from_user else 'Unknown'}"
            )

            reply_markup = None
            if _is_valid_url(invite_link):
                reply_markup = InlineKeyboardMarkup(
                    [[InlineKeyboardButton("sᴇᴇ ɢʀᴏᴜᴘ 👀", url=invite_link.strip())]]
                )

            await safe_send_photo(
                LOGGER_ID,
                photo=random.choice(PHOTOS),
                caption=caption,
                reply_markup=reply_markup
            )
    except Exception as e:
        _LOGGER.warning("Error in join_watcher: %s", e)

@app.on_message(filters.left_chat_member)
@capture_err
async def on_left_chat_member(_, message: Message):
    try:
        await _ensure_bot_info()
        if BOT_INFO is None or BOT_ID is None:
            return

        if not message.left_chat_member or message.left_chat_member.id != BOT_ID:
            return

        remover = message.from_user.mention if message.from_user else "<b>ᴜɴᴋɴᴏᴡɴ ᴜsᴇʀ</b>"
        chat = message.chat
        safe_title = html.escape((chat.title or "Unknown")[:150])
        bot_u = html.escape(BOT_INFO.username or app.username or BOT_USERNAME or "")

        text = (
            "✫ <b><u>#ʟᴇғᴛ_ɢʀᴏᴜᴘ</u></b> ✫\n\n"
            f"📌 <b>ᴄʜᴀᴛ ɴᴀᴍᴇ:</b> <code>{safe_title}</code>\n"
            f"🆔 <b>ᴄʜᴀᴛ ɪᴅ:</b> <code>{chat.id}</code>\n"
            f"👤 <b>ʀᴇᴍᴏᴠᴇᴅ ʙʏ:</b> {remover}\n"
            f"🤖 <b>ʙᴏᴛ:</b> @{bot_u}"
        )

        max_retries = 3
        for attempt in range(max_retries):
            try:
                await app.send_message(LOGGER_ID, text, parse_mode=ParseMode.HTML)
                break
            except errors.FloodWait as e:
                await asyncio.sleep(min(int(e.value), 60) + 1)
            except Exception as e:
                if attempt == max_retries - 1:
                    _LOGGER.warning("Failed to send left chat message after %s attempts: %s", max_retries, e)
    except Exception as e:
        _LOGGER.warning("Error in on_left_chat_member: %s", e)
