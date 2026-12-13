# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import blacklist_chat, blacklisted_chats, get_assistant, whitelist_chat
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err


@app.on_message(filters.command(["blchat", "blacklistchat"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def blacklist_chat_func(client, message: Message, _):
    if len(message.command) != 2:
        return await message.reply_text(_["black_1"])
    try:
        chat_id = int(message.command[1])
    except ValueError:
        return await message.reply_text("Invalid chat ID. Please provide a numeric chat ID.")
    if chat_id >= 0:
        return await message.reply_text("Provide a valid group or channel ID (negative integer).")
    if chat_id in await blacklisted_chats():
        return await message.reply_text(_["black_2"])
    blacklisted = await blacklist_chat(chat_id)
    if blacklisted:
        await message.reply_text(_["black_3"])
    else:
        await message.reply_text(_["black_9"])
    with contextlib.suppress(Exception):
        await StreamController.stop_stream(chat_id)
    with contextlib.suppress(Exception):
        ub = await get_assistant(chat_id)
        if ub is not None:
            await ub.leave_chat(chat_id)
    with contextlib.suppress(Exception):
        await app.leave_chat(chat_id)


@app.on_message(
    filters.command(["whitelistchat", "unblacklistchat", "unblchat"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot
)
@capture_err
@language
async def white_funciton(client, message: Message, _):
    if len(message.command) != 2:
        return await message.reply_text(_["black_4"])
    try:
        chat_id = int(message.command[1])
    except ValueError:
        return await message.reply_text("Invalid chat ID. Please provide a numeric chat ID.")
    if chat_id not in await blacklisted_chats():
        return await message.reply_text(_["black_5"])
    whitelisted = await whitelist_chat(chat_id)
    if whitelisted:
        return await message.reply_text(_["black_6"])
    await message.reply_text(_["black_9"])


@app.on_message(filters.command(["blchats", "blacklistedchats"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def all_chats(client, message: Message, _):
    text = _["black_7"]
    bl_ids = list(await blacklisted_chats())[:60]
    sem = asyncio.Semaphore(8)

    async def _get_title(cid):
        async with sem:
            try:
                return (await app.get_chat(cid)).title or "ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀᴛ"
            except Exception:
                return "ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀᴛ"

    titles = await asyncio.gather(*(_get_title(cid) for cid in bl_ids))
    j = 0
    for count, (chat_id, title) in enumerate(zip(bl_ids, titles), 1):
        j = 1
        safe_title = html.escape(title)
        line = f"{count}. {safe_title}[<code>{chat_id}</code>]\n"
        if len(text) + len(line) < 3900:
            text += line
    if j == 0:
        await message.reply_text(_["black_8"].format(app.mention), parse_mode=ParseMode.HTML)
    else:
        await message.reply_text(text, parse_mode=ParseMode.HTML)
