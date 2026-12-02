# Authored By Certified Coders © 2025
import contextlib
import time
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import YouTube, app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.misc import db
from AnnieXMedia.utils import AdminRightsCheck, seconds_to_min
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


@app.on_message(
    filters.command(["seek", "cseek", "seekback", "cseekback"])
    & filters.group
    & ~BANNED_USERS
)
@capture_err
@AdminRightsCheck
async def seek_comm(cli, message: Message, _, chat_id):
    if len(message.command) == 1:
        return await message.reply_text(_["admin_20"])
    query = message.command[1].strip()
    if not (query.isascii() and query.isdigit()):
        return await message.reply_text(_["admin_21"])
    playing = db.get(chat_id)
    if not playing:
        return await message.reply_text(_["queue_2"])
    try:
        duration_seconds = int(playing[0]["seconds"])
    except (ValueError, TypeError):
        return await message.reply_text(_["admin_22"])
    if duration_seconds == 0:
        return await message.reply_text(_["admin_22"])
    file_path = str(playing[0]["file"])
    if "index_" in file_path or "live_" in file_path:
        return await message.reply_text(_["admin_22"])
    try:
        duration_played = int(playing[0]["played"])
    except (ValueError, TypeError):
        duration_played = 0
    duration_to_skip = int(query)
    duration = playing[0]["dur"]
    if message.command[0].lower().endswith("back"):
        if (duration_played - duration_to_skip) <= 10:
            return await message.reply_text(
                text=_["admin_23"].format(seconds_to_min(duration_played), duration),
                reply_markup=close_markup(_),
            )
        to_seek = duration_played - duration_to_skip + 1
    else:
        if (duration_seconds - (duration_played + duration_to_skip)) <= 10:
            return await message.reply_text(
                text=_["admin_23"].format(seconds_to_min(duration_played), duration),
                reply_markup=close_markup(_),
            )
        to_seek = duration_played + duration_to_skip + 1
    mystic = await message.reply_text(_["admin_24"])
    check = (playing[0]).get("speed_path")
    if check:
        file_path = check
    elif "vid_" in file_path:
        n, file_path = await YouTube.video(playing[0]["vidid"], True)
        if n == 0 or not file_path:
            return await mystic.edit_text(_["admin_22"], reply_markup=close_markup(_))
    try:
        await StreamController.seek_stream(
            chat_id,
            file_path,
            seconds_to_min(to_seek),
            duration,
            playing[0]["streamtype"],
        )
    except Exception:
        return await mystic.edit_text(_["admin_26"], reply_markup=close_markup(_))
    if db.get(chat_id) and isinstance(db[chat_id][0], dict):
        if message.command[0].lower().endswith("back"):
            db[chat_id][0]["played"] = max(0, duration_played - duration_to_skip)
        else:
            db[chat_id][0]["played"] = min(duration_seconds, duration_played + duration_to_skip)
        db[chat_id][0]["played_started_at"] = time.time()
    user_mention = message.from_user.mention if message.from_user else "Admin"
    with contextlib.suppress(Exception):
        await mystic.edit_text(
            text=_["admin_25"].format(seconds_to_min(to_seek), user_mention),
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )
