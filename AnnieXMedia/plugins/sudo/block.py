# Authored By Certified Coders © 2025
import contextlib
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import (
    add_banned_user,
    get_banned_users,
    is_banned_user,
    is_gbanned_user,
    remove_banned_user,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.extraction import extract_user
from config import BANNED_USERS


@app.on_message(filters.command(["block"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def useradd(client, message: Message, _):
    replied = (
        message.reply_to_message
        if message.reply_to_message and not getattr(message.reply_to_message, "forum_topic_created", None)
        else None
    )
    if not replied and len(message.command) != 2:
        return await message.reply_text(_["general_1"])
    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    bot_id = getattr(getattr(app, "me", None), "id", None) or getattr(app, "id", None)
    if user.id in SUDOERS or (bot_id and user.id == bot_id):
        return await message.reply_text("🚫 Cannot block a sudoer or the bot itself.")
    if await is_banned_user(user.id) or user.id in BANNED_USERS:
        return await message.reply_text(_["block_1"].format(user.mention), parse_mode=ParseMode.HTML)
    if not await add_banned_user(user.id):
        return await message.reply_text("⚠️ Database write failed while blocking user.")
    BANNED_USERS.add(user.id)
    await message.reply_text(_["block_2"].format(user.mention), parse_mode=ParseMode.HTML)


@app.on_message(filters.command(["unblock"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def userdel(client, message: Message, _):
    replied = (
        message.reply_to_message
        if message.reply_to_message and not getattr(message.reply_to_message, "forum_topic_created", None)
        else None
    )
    if not replied and len(message.command) != 2:
        return await message.reply_text(_["general_1"])
    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    if not await is_banned_user(user.id) and user.id not in BANNED_USERS:
        return await message.reply_text(_["block_3"].format(user.mention), parse_mode=ParseMode.HTML)
    if not await remove_banned_user(user.id):
        return await message.reply_text("⚠️ Database write failed while unblocking user.")
    if not await is_gbanned_user(user.id):
        BANNED_USERS.discard(user.id)
    await message.reply_text(_["block_4"].format(user.mention), parse_mode=ParseMode.HTML)


@app.on_message(filters.command(["blocked", "blockedusers", "blusers"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def sudoers_list(client, message: Message, _):
    blocked_ids = await get_banned_users()
    if not blocked_ids:
        return await message.reply_text(_["block_5"])
    mystic = await message.reply_text(_["block_6"])
    users_map = {}
    for i in range(0, len(blocked_ids), 100):
        with contextlib.suppress(Exception):
            fetched = await app.get_users(blocked_ids[i : i + 100])
            if not isinstance(fetched, list):
                fetched = [fetched]
            for u in fetched:
                if u:
                    users_map[u.id] = u
    msg = _["block_7"]
    count = 0
    for uid in blocked_ids:
        u = users_map.get(uid)
        user_str = (u.mention or html.escape(u.first_name or str(uid))) if u else f"<code>{uid}</code>"
        count += 1
        if len(msg) < 3900:
            msg += f"{count}➤ {user_str}\n"
    if len(msg) >= 3900:
        msg += f"\n... and {count - msg.count('➤')} more users."
    return await mystic.edit_text(msg, parse_mode=ParseMode.HTML)
