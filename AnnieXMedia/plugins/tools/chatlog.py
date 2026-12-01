# Authored By Certified Coders © 2025
import asyncio
import random
import urllib.parse
from pyrogram import filters, errors, types
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup
from typing import Optional

from config import LOGGER_ID
from AnnieXMedia import app
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.database import add_served_chat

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
    safe_caption = (caption or "")[:1024]
    for attempt in range(max_retries):
        try:
            return await app.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=safe_caption,
                reply_markup=reply_markup
            )
        except errors.FloodWait as e:
            await asyncio.sleep(min(int(e.value), 60) + 1)
        except errors.ButtonUrlInvalid:
            return await app.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=safe_caption
            )
        except Exception as e:
            if attempt == max_retries - 1:
                _LOGGER.warning("Failed to send photo after %s attempts: %s", max_retries, e)
                raise
            await asyncio.sleep(1)

@app.on_message(filters.new_chat_members)
async def join_watcher(_, message: Message):
    try:
        await _ensure_bot_info()
        if BOT_INFO is None or BOT_ID is None:
            return
        if not message.new_chat_members or not any(m.id == BOT_ID for m in message.new_chat_members):
            return

        chat = message.chat
        try:
            await add_served_chat(chat.id)
        except Exception:
            pass
        try:
            invite_link = await app.export_chat_invite_link(chat.id)
        except Exception:
            invite_link = None

        for member in message.new_chat_members:
            if member.id != BOT_ID:
                continue

            member_count = "?"
            try:
                member_count = await app.get_chat_members_count(chat.id)
            except errors.FloodWait as fw:
                await asyncio.sleep(min(int(fw.value), 60) + 1)
                try:
                    member_count = await app.get_chat_members_count(chat.id)
                except Exception:
                    member_count = "?"
            except Exception:
                pass

            safe_title = (chat.title or "Unknown").replace("`", "'")
            caption = (
                "📝 **ᴍᴜsɪᴄ ʙᴏᴛ ᴀᴅᴅᴇᴅ ɪɴ ᴀ ɴᴇᴡ ɢʀᴏᴜᴘ**\n\n"
                "❅─────✧❅✦❅✧─────❅\n\n"
                f"📌 **ᴄʜᴀᴛ ɴᴀᴍᴇ:** `{safe_title}`\n"
                f"🍂 **ᴄʜᴀᴛ ɪᴅ:** `{chat.id}`\n"
                f"🔐 **ᴄʜᴀᴛ ᴜsᴇʀɴᴀᴍᴇ:** @{chat.username if chat.username else 'Private'}\n"
                f"🛰 **ᴄʜᴀᴛ ʟɪɴᴋ:** [ᴄʟɪᴄᴋ ʜᴇʀᴇ]({invite_link or 'https://t.me/'})\n"
                f"📈 **ɢʀᴏᴜᴘ ᴍᴇᴍʙᴇʀs:** `{member_count}`\n"
                f"🤔 **ᴀᴅᴅᴇᴅ ʙʏ:** {message.from_user.mention if message.from_user else 'Unknown'}"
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
async def on_left_chat_member(_, message: Message):
    try:
        await _ensure_bot_info()
        if BOT_INFO is None or BOT_ID is None:
            return

        if not message.left_chat_member or message.left_chat_member.id != BOT_ID:
            return

        remover = message.from_user.mention if message.from_user else "**ᴜɴᴋɴᴏᴡɴ ᴜsᴇʀ**"
        chat = message.chat
        safe_title = (chat.title or "Unknown").replace("`", "'")

        text = (
            "✫ **<u>#ʟᴇғᴛ_ɢʀᴏᴜᴘ</u>** ✫\n\n"
            f"📌 **ᴄʜᴀᴛ ɴᴀᴍᴇ:** `{safe_title}`\n"
            f"🆔 **ᴄʜᴀᴛ ɪᴅ:** `{chat.id}`\n"
            f"👤 **ʀᴇᴍᴏᴠᴇᴅ ʙʏ:** {remover}\n"
            f"🤖 **ʙᴏᴛ:** @{BOT_INFO.username}"
        )[:4096]

        max_retries = 3
        for attempt in range(max_retries):
            try:
                await app.send_message(LOGGER_ID, text)
                break
            except errors.FloodWait as e:
                await asyncio.sleep(min(int(e.value), 60) + 1)
            except Exception as e:
                if attempt == max_retries - 1:
                    _LOGGER.warning("Failed to send left chat message after %s attempts: %s", max_retries, e)
    except Exception as e:
        _LOGGER.warning("Error in on_left_chat_member: %s", e)
