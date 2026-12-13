# Authored By Certified Coders © 2025
import contextlib
import time
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
import config
from AnnieXMedia.core.call import (
    StreamController,
    get_track_elapsed_seconds,
    resolve_track_source,
)
from AnnieXMedia.misc import db
from AnnieXMedia.utils import AdminRightsCheck, seconds_to_min
from AnnieXMedia.utils.database import is_music_playing, music_on
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


@app.on_message(
    filters.command(["seek", "cseek", "seekback", "cseekback"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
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
    duration_played = get_track_elapsed_seconds(playing[0], is_playing=await is_music_playing(chat_id))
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
    head_track = playing[0]
    check = head_track.get("speed_path")
    if check:
        file_path = check
    elif "vid_" in file_path:
        is_vid = str(head_track.get("streamtype") or "") == "video"
        old_file = str(head_track.get("file") or "")
        file_path, direct, _is_live = await resolve_track_source(
            dict(head_track), is_video=is_vid, prefer_download=True
        )
        if not file_path:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_["admin_22"], reply_markup=close_markup(_))
            return
        if direct:
            async with StreamController._lock_for(chat_id):
                q_chk = db.get(chat_id)
                if q_chk and q_chk[0] is head_track:
                    if old_file in config.autoclean:
                        with contextlib.suppress(ValueError):
                            config.autoclean.remove(old_file)
                    q_chk[0]["file"] = file_path
    try:
        await StreamController.seek_stream(
            chat_id,
            file_path,
            seconds_to_min(to_seek),
            duration,
            head_track["streamtype"],
        )
    except Exception:
        with contextlib.suppress(Exception):
            await mystic.edit_text(_["admin_26"], reply_markup=close_markup(_))
        return
    if not await is_music_playing(chat_id):
        await music_on(chat_id)
    async with StreamController._lock_for(chat_id):
        q_chk = db.get(chat_id)
        if q_chk and q_chk[0] is head_track and isinstance(q_chk[0], dict):
            if message.command[0].lower().endswith("back"):
                q_chk[0]["played"] = max(0, duration_played - duration_to_skip)
            else:
                q_chk[0]["played"] = min(duration_seconds, duration_played + duration_to_skip)
            q_chk[0]["_played_f"] = float(q_chk[0]["played"])
            q_chk[0]["_seeker_last_int"] = int(q_chk[0]["played"])
            q_chk[0]["played_started_at"] = time.time()
    user_mention = message.from_user.mention if message.from_user else "Admin"
    with contextlib.suppress(Exception):
        await mystic.edit_text(
            text=_["admin_25"].format(seconds_to_min(to_seek), user_mention),
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )
