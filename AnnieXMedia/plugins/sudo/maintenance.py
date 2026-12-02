# Authored By Certified Coders © 2025
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import (
    get_lang,
    is_maintenance,
    maintenance_off,
    maintenance_on,
)
from AnnieXMedia.utils.errors import capture_err
from strings import get_string


@app.on_message(filters.command(["maintenance"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def maintenance(client, message: Message):
    try:
        language = await get_lang(message.chat.id)
        _ = get_string(language)
    except Exception:
        _ = get_string("en")
    usage = _["maint_1"]
    if len(message.command) != 2:
        return await message.reply_text(usage, parse_mode=ParseMode.HTML)
    state = message.command[1].strip().lower()
    if state == "enable":
        if await is_maintenance() is False:
            await message.reply_text(_["maint_4"], parse_mode=ParseMode.HTML)
        else:
            await maintenance_on()
            await message.reply_text(_["maint_2"].format(app.mention), parse_mode=ParseMode.HTML)
    elif state == "disable":
        if await is_maintenance() is False:
            await maintenance_off()
            await message.reply_text(_["maint_3"].format(app.mention), parse_mode=ParseMode.HTML)
        else:
            await message.reply_text(_["maint_5"], parse_mode=ParseMode.HTML)
    else:
        await message.reply_text(usage, parse_mode=ParseMode.HTML)
