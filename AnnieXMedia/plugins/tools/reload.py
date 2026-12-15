# Authored By Certified Coders © 2025
import asyncio
import contextlib
import time

from pyrogram import filters
from pyrogram.enums import ChatMembersFilter, ChatMemberStatus
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import get_assistant, get_authuser_names, get_cmode
from AnnieXMedia.utils.decorators import AdminActual, language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import alpha_to_int, get_readable_time
from config import BANNED_USERS, adminlist



rel = {}

# ── /reload, /refresh, /admincache ──
@app.on_message(
    filters.command(["admincache", "reload", "refresh"], prefixes=["/", "!", "."])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@language
async def reload_admin_cache(client, message: Message, _):
    try:
        if message.chat.id in rel and rel[message.chat.id] > time.time():
            left = get_readable_time((int(rel[message.chat.id]) - int(time.time())))
            return await message.reply_text(_["reload_1"].format(left))

        new_admins = []
        async for user in app.get_chat_members(message.chat.id, filter=ChatMembersFilter.ADMINISTRATORS):
            if user.user and (
                user.status == ChatMemberStatus.OWNER
                or (user.privileges and user.privileges.can_manage_video_chats)
            ):
                new_admins.append(user.user.id)

        authusers = await get_authuser_names(message.chat.id)
        for user in authusers:
            user_id = await alpha_to_int(user)
            if user_id not in new_admins:
                new_admins.append(user_id)
        adminlist[message.chat.id] = new_admins

        now = time.time()
        if len(rel) > 512:
            for k in list(rel.keys()):
                if rel[k] <= now:
                    rel.pop(k, None)
        rel[message.chat.id] = int(now) + 180
        await message.reply_text(_["reload_2"])
    except Exception:
        await message.reply_text(_["reload_3"])


# ── /reboot ──
@app.on_message(filters.command("reboot") & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminActual
async def restart_bot(client, message: Message, _):
    mystic = await message.reply_text(_["reload_4"].format(app.mention))
    await asyncio.sleep(1)

    try:
        db[message.chat.id] = []
        await StreamController.force_stop_stream(message.chat.id)
    except Exception:
        pass

    userbot = await get_assistant(message.chat.id)
    if userbot:
        try:
            await userbot.resolve_peer(message.chat.username or message.chat.id)
        except Exception:
            pass

    chat_id = await get_cmode(message.chat.id)
    if chat_id:
        try:
            got = await app.get_chat(chat_id)
            userbot = await get_assistant(chat_id)
            if userbot:
                await userbot.resolve_peer(got.username or chat_id)
            db[chat_id] = []
            await StreamController.force_stop_stream(chat_id)
        except Exception:
            pass

    with contextlib.suppress(Exception):
        await mystic.edit_text(_["reload_5"].format(app.mention))
