# Authored By Certified Coders © 2025
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.utils.database import is_music_playing, music_off
from AnnieXMedia.utils.decorators import AdminRightsCheck
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


@app.on_message(filters.command(["pause", "cpause"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminRightsCheck
async def pause_admin(cli, message: Message, _, chat_id):
    if not await is_music_playing(chat_id):
        return await message.reply_text(_["admin_1"])
    await StreamController.pause_stream(chat_id)
    await music_off(chat_id)
    user_mention = message.from_user.mention if message.from_user else "Admin"
    await message.reply_text(
        _["admin_2"].format(user_mention),
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )
