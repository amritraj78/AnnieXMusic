# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.utils.database import get_playmode, get_playtype, is_nonadmin_chat
from AnnieXMedia.utils.decorators import language
from AnnieXMedia.utils.inline.settings import playmode_users_markup
from config import BANNED_USERS
from AnnieXMedia.utils.errors import capture_err


@app.on_message(
    filters.command(["playmode", "mode"], prefixes=["/", "!"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@language
@capture_err
async def playmode_(client, message: Message, _):
    playmode, is_non_admin, playty = await asyncio.gather(
        get_playmode(message.chat.id),
        is_nonadmin_chat(message.chat.id),
        get_playtype(message.chat.id),
    )
    Direct = True if playmode == "Direct" else None
    Group = True if not is_non_admin else None
    Playtype = None if playty == "Everyone" else True
    buttons = playmode_users_markup(_, Direct, Group, Playtype)
    title = html.escape(message.chat.title or "Group")
    await message.reply_text(
        _["play_22"].format(title),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(buttons),
    )
