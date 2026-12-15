# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import LOGGER_ID, OWNER_ID

destination_group_id = LOGGER_ID

@app.on_message(filters.command(["post"], prefixes=["/", "!"]) & filters.user(OWNER_ID) & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def copy_messages(_, message):
    if not message.reply_to_message:
        return await message.reply("Reply to a message to post it. Usage: /post [chat_id]")

    dest = destination_group_id
    if len(message.command) > 1:
        try:
            dest = int(message.command[1])
        except ValueError:
            dest = message.command[1]

    try:
        await message.reply_to_message.copy(dest)
        await message.reply("ᴘᴏsᴛ sᴜᴄᴄᴇssғᴜʟ ᴅᴏɴᴇ ")
    except Exception as e:
        await message.reply(f"Failed to post: <code>{html.escape(str(e))}</code>", parse_mode=ParseMode.HTML)
