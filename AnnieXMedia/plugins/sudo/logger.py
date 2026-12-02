# Authored By Certified Coders © 2025
from pyrogram import filters

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import add_off, add_on
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err


@app.on_message(filters.command(["logger"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def logger(client, message, _):
    usage = _["log_1"]
    if len(message.command) != 2:
        return await message.reply_text(usage)
    state = message.command[1].strip().lower()
    if state == "enable":
        await add_on(2)
        await message.reply_text(_["log_2"])
    elif state == "disable":
        await add_off(2)
        await message.reply_text(_["log_3"])
    else:
        await message.reply_text(usage)
