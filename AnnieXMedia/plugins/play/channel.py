# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ChatMembersFilter, ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.utils.database import set_cmode
from AnnieXMedia.utils.decorators.admins import AdminActual
from AnnieXMedia.utils.errors import capture_err

from config import BANNED_USERS


@app.on_message(filters.command(["channelplay"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminActual
async def playmode_(client, message: Message, _):
    if len(message.command) < 2:
        return await message.reply_text(
            _["cplay_1"].format(html.escape(message.chat.title or "Chat")),
            parse_mode=ParseMode.HTML,
        )
    query = message.command[1].lower().strip()
    if query == "disable":
        await set_cmode(message.chat.id, None)
        return await message.reply_text(_["cplay_7"], parse_mode=ParseMode.HTML)
    elif query == "linked":
        chat = await app.get_chat(message.chat.id)
        if chat.linked_chat:
            chat_id = chat.linked_chat.id
            await set_cmode(message.chat.id, chat_id)
            return await message.reply_text(
                _["cplay_3"].format(html.escape(chat.linked_chat.title or "Channel"), chat.linked_chat.id),
                parse_mode=ParseMode.HTML,
            )
        else:
            return await message.reply_text(_["cplay_2"], parse_mode=ParseMode.HTML)
    else:
        try:
            peer_ref = int(query) if query.lstrip("-").isdigit() else query
            chat = await app.get_chat(peer_ref)
        except Exception:
            return await message.reply_text(_["cplay_4"], parse_mode=ParseMode.HTML)
        if chat.type != ChatType.CHANNEL:
            return await message.reply_text(_["cplay_5"], parse_mode=ParseMode.HTML)
        cusn = None
        crid = None
        try:
            async for user in app.get_chat_members(
                chat.id, filter=ChatMembersFilter.ADMINISTRATORS
            ):
                if user.status == ChatMemberStatus.OWNER:
                    cusn = user.user.username if user.user else None
                    crid = user.user.id if user.user else None
                    break
        except Exception:
            return await message.reply_text(_["cplay_4"], parse_mode=ParseMode.HTML)
        if not message.from_user or crid != message.from_user.id:
            return await message.reply_text(
                _["cplay_6"].format(html.escape(chat.title or "Channel"), html.escape(cusn or "Hidden")),
                parse_mode=ParseMode.HTML,
            )
        await set_cmode(message.chat.id, chat.id)
        return await message.reply_text(
            _["cplay_3"].format(html.escape(chat.title or "Channel"), chat.id),
            parse_mode=ParseMode.HTML,
        )
