# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils import get_readable_time
from AnnieXMedia.utils.database import (
    add_gban_user,
    get_gbanned,
    get_served_chats,
    is_banned_user,
    is_gbanned_user,
    remove_gban_user,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.extraction import extract_user
from config import BANNED_USERS


@app.on_message(filters.command(["gban", "globalban"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def global_ban(client, message: Message, _):
    if not message.reply_to_message:
        if len(message.command) != 2:
            return await message.reply_text(_["general_1"])
    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    admin_id = message.from_user.id if message.from_user else 0
    admin_mention = message.from_user.mention if message.from_user else "Admin"
    if user.id == admin_id:
        return await message.reply_text(_["gban_1"])
    elif user.id == app.id:
        return await message.reply_text(_["gban_2"])
    elif user.id in SUDOERS:
        return await message.reply_text(_["gban_3"])
    is_gbanned = await is_gbanned_user(user.id)
    if is_gbanned:
        return await message.reply_text(_["gban_4"].format(user.mention), parse_mode=ParseMode.HTML)
    if not await add_gban_user(user.id):
        return await message.reply_text("⚠️ Database write failed while applying global ban.")
    BANNED_USERS.add(user.id)
    served_chats = [int(chat["chat_id"]) for chat in await get_served_chats() if chat.get("chat_id")]
    time_expected = get_readable_time(len(served_chats))
    mystic = await message.reply_text(
        _["gban_5"].format(user.mention, time_expected), parse_mode=ParseMode.HTML
    )
    number_of_chats = 0
    sem = asyncio.Semaphore(10)

    async def _ban_one(cid: int) -> int:
        async with sem:
            for attempt in range(2):
                try:
                    await app.ban_chat_member(cid, user.id)
                    return 1
                except FloodWait as fw:
                    wait_s = min(int(getattr(fw, "value", 1) or 1), 60)
                    if attempt == 0:
                        await asyncio.sleep(wait_s + 0.5)
                        continue
                    return 0
                except Exception:
                    return 0
            return 0

    results = await asyncio.gather(*(_ban_one(cid) for cid in served_chats))
    number_of_chats = sum(results)
    chat_title = html.escape(message.chat.title if message.chat.title else "Private")
    await message.reply_text(
        _["gban_6"].format(
            app.mention,
            chat_title,
            message.chat.id,
            user.mention,
            user.id,
            admin_mention,
            number_of_chats,
        ),
        parse_mode=ParseMode.HTML,
    )
    with contextlib.suppress(Exception):
        await mystic.delete()


@app.on_message(filters.command(["ungban"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def global_un(client, message: Message, _):
    if not message.reply_to_message:
        if len(message.command) != 2:
            return await message.reply_text(_["general_1"])
    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    is_gbanned = await is_gbanned_user(user.id)
    if not is_gbanned:
        return await message.reply_text(_["gban_7"].format(user.mention), parse_mode=ParseMode.HTML)
    if not await remove_gban_user(user.id):
        return await message.reply_text("⚠️ Database write failed while removing global ban.")
    if not await is_banned_user(user.id):
        BANNED_USERS.discard(user.id)
    served_chats = [int(chat["chat_id"]) for chat in await get_served_chats() if chat.get("chat_id")]
    time_expected = get_readable_time(len(served_chats))
    mystic = await message.reply_text(
        _["gban_8"].format(user.mention, time_expected), parse_mode=ParseMode.HTML
    )
    number_of_chats = 0
    sem = asyncio.Semaphore(10)

    async def _unban_one(cid: int) -> int:
        async with sem:
            for attempt in range(2):
                try:
                    await app.unban_chat_member(cid, user.id)
                    return 1
                except FloodWait as fw:
                    wait_s = min(int(getattr(fw, "value", 1) or 1), 60)
                    if attempt == 0:
                        await asyncio.sleep(wait_s + 0.5)
                        continue
                    return 0
                except Exception:
                    return 0
            return 0

    results = await asyncio.gather(*(_unban_one(cid) for cid in served_chats))
    number_of_chats = sum(results)
    await message.reply_text(
        _["gban_9"].format(user.mention, number_of_chats), parse_mode=ParseMode.HTML
    )
    with contextlib.suppress(Exception):
        await mystic.delete()


@app.on_message(filters.command(["gbannedusers", "gbanlist"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def gbanned_list(client, message: Message, _):
    users = await get_gbanned()
    if not users:
        return await message.reply_text(_["gban_10"])
    mystic = await message.reply_text(_["gban_11"])
    users_map = {}
    for i in range(0, len(users), 100):
        with contextlib.suppress(Exception):
            fetched = await app.get_users(users[i : i + 100])
            if not isinstance(fetched, list):
                fetched = [fetched]
            for u in fetched:
                if u:
                    users_map[u.id] = u
    msg = _["gban_12"]
    count = 0
    for user_id in users:
        count += 1
        u = users_map.get(user_id)
        user_str = (u.mention or html.escape(u.first_name or str(user_id))) if u else f"<code>{user_id}</code>"
        if len(msg) < 3900:
            msg += f"{count}➤ {user_str}\n"
    if len(msg) >= 3900:
        msg += f"\n... and {count - msg.count('➤')} more users."
    return await mystic.edit_text(msg, parse_mode=ParseMode.HTML)
