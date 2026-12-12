# Authored By Certified Coders © 2025
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import autoend_off, autoend_on, is_autoend
from AnnieXMedia.utils.errors import capture_err


@app.on_message(filters.command("autoend") & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def auto_end_stream(_, message: Message):
    cur = "✅ ᴇɴᴀʙʟᴇᴅ" if await is_autoend() else "⛔ ᴅɪsᴀʙʟᴇᴅ"
    usage = f"<b>ᴀᴜᴛᴏ ᴇɴᴅ sᴛʀᴇᴀᴍ :</b> <code>{cur}</code>\n\n<b>ᴜsᴀɢᴇ :</b>\n/autoend [ᴇɴᴀʙʟᴇ | ᴅɪsᴀʙʟᴇ]"
    if len(message.command) != 2:
        return await message.reply_text(usage, parse_mode=ParseMode.HTML)
    state = message.command[1].strip().lower()
    if state in ("enable", "on", "1", "yes"):
        await autoend_on()
        await message.reply_text(
            "» ᴀᴜᴛᴏ ᴇɴᴅ sᴛʀᴇᴀᴍ ᴇɴᴀʙʟᴇᴅ.\n\nᴀssɪsᴛᴀɴᴛ ᴡɪʟʟ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ʟᴇᴀᴠᴇ ᴛʜᴇ ᴠɪᴅᴇᴏᴄʜᴀᴛ ᴀғᴛᴇʀ ғᴇᴡ ᴍɪɴs ᴡʜᴇɴ ɴᴏ ᴏɴᴇ ɪs ʟɪsᴛᴇɴɪɴɢ."
        )
    elif state in ("disable", "off", "0", "no"):
        await autoend_off()
        await message.reply_text("» ᴀᴜᴛᴏ ᴇɴᴅ sᴛʀᴇᴀᴍ ᴅɪsᴀʙʟᴇᴅ.")
    else:
        await message.reply_text(usage, parse_mode=ParseMode.HTML)
