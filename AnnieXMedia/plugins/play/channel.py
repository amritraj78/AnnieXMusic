# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ChatMembersFilter, ChatMemberStatus, ChatType
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.utils.database import set_cmode
from AnnieXMedia.utils.decorators.admins import AdminActual
from AnnieXMedia.utils.errors import capture_err

from config import BANNED_USERS


@app.on_message(filters.command(["channelplay"]) & filters.group & ~BANNED_USERS)
@AdminActual
@capture_err

async def playmode_(client, message: Message, _):
    if len(message.command) < 2:
        return await message.reply_text(_["cplay_1"].format(html.escape(message.chat.title or "Chat")))
    query = message.command[1].lower().strip()
    if (str(query)).lower() == "disable":
        await set_cmode(message.chat.id, None)
        return await message.reply_text(_["cplay_7"])
    elif str(query) == "linked":
        chat = await app.get_chat(message.chat.id)
        if chat.linked_chat:
            chat_id = chat.linked_chat.id
            await set_cmode(message.chat.id, chat_id)
            return await message.reply_text(
                _["cplay_3"].format(html.escape(chat.linked_chat.title or "Channel"), chat.linked_chat.id)
            )
        else:
            return await message.reply_text(_["cplay_2"])
    else:
        try:
            chat = await app.get_chat(query)
        except Exception:
            return await message.reply_text(_["cplay_4"])
        if chat.type != ChatType.CHANNEL:
            return await message.reply_text(_["cplay_5"])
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
            return await message.reply_text(_["cplay_4"])
        if not message.from_user or crid != message.from_user.id:
            return await message.reply_text(_["cplay_6"].format(html.escape(chat.title or "Channel"), cusn or "Hidden"))
        await set_cmode(message.chat.id, chat.id)
        return await message.reply_text(_["cplay_3"].format(html.escape(chat.title or "Channel"), chat.id))
