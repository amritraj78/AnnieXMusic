# Authored By Certified Coders © 2025
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.utils.database import set_loop
from AnnieXMedia.utils.decorators import AdminRightsCheck
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


@app.on_message(
    filters.command(["end", "stop", "cend", "cstop"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot
)
@capture_err
@AdminRightsCheck
async def stop_music(cli, message: Message, _, chat_id):
    if not len(message.command) == 1:
        return
    await StreamController.stop_stream(chat_id)
    await set_loop(chat_id, 0)
    user_mention = message.from_user.mention if message.from_user else "Admin"
    await message.reply_text(
        _["admin_5"].format(user_mention),
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )
