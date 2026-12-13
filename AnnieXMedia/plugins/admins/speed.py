# Authored By Certified Coders © 2025
import contextlib
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

import config
from config import BANNED_USERS
from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController, get_audio_settings, resolve_track_source
from AnnieXMedia.misc import db
from AnnieXMedia.utils import AdminRightsCheck
from AnnieXMedia.utils.database import get_cmode, is_active_chat
from AnnieXMedia.utils.decorators.admins import ActualAdminCB
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup, speed_markup

checker: set[int] = set()


@app.on_message(
    filters.command(["cspeed", "speed", "cslow", "slow", "playback", "cplayback"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@AdminRightsCheck
async def playback(cli, message: Message, _, chat_id):
    playing = db.get(chat_id)
    if not playing:
        return await message.reply_text(_["queue_2"])
    try:
        duration_seconds = int(playing[0].get("seconds") or 0)
    except (TypeError, ValueError):
        duration_seconds = 0
    if duration_seconds == 0:
        return await message.reply_text(_["admin_27"])
    file_path = str(playing[0].get("file") or "")
    if "live_" in file_path or "index_" in file_path:
        return await message.reply_text(_["admin_27"])
    upl = speed_markup(_, chat_id)
    return await message.reply_text(
        text=_["admin_28"].format(app.mention),
        parse_mode=ParseMode.HTML,
        reply_markup=upl,
    )


@app.on_callback_query(filters.regex(r"^SpeedUP\s") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def manage_callback(client, CallbackQuery, _):
    if not CallbackQuery.from_user or not CallbackQuery.message:
        return await CallbackQuery.answer("Action not allowed.", show_alert=True)
    parts = CallbackQuery.data.strip().split(None, 1)
    if len(parts) < 2 or "|" not in parts[1]:
        return
    chat, speed = parts[1].split("|", 1)
    try:
        chat_id = int(chat)
    except ValueError:
        return
    allowed = {CallbackQuery.message.chat.id}
    cmode_id = await get_cmode(CallbackQuery.message.chat.id)
    if cmode_id:
        allowed.add(cmode_id)
    if chat_id not in allowed:
        return await CallbackQuery.answer("Unauthorized chat control.", show_alert=True)
    if not await is_active_chat(chat_id):
        return await CallbackQuery.answer(_["general_5"], show_alert=True)
    playing = db.get(chat_id)
    if not playing:
        return await CallbackQuery.answer(_["queue_2"], show_alert=True)
    try:
        duration_seconds = int(playing[0].get("seconds") or 0)
    except (TypeError, ValueError):
        duration_seconds = 0
    if duration_seconds == 0:
        return await CallbackQuery.answer(_["admin_27"], show_alert=True)
    file_path = str(playing[0].get("file") or "")
    if "live_" in file_path or "index_" in file_path:
        return await CallbackQuery.answer(_["admin_27"], show_alert=True)
    checkspeed = playing[0].get("speed")
    if checkspeed is None:
        checkspeed = get_audio_settings(chat_id).get("speed")
    if checkspeed is not None:
        try:
            if abs(float(checkspeed) - float(speed)) < 0.01 and str(speed) == "1.0":
                return await CallbackQuery.answer(_["admin_29"], show_alert=True)
        except (TypeError, ValueError):
            pass
    elif str(speed) == "1.0":
        return await CallbackQuery.answer(_["admin_29"], show_alert=True)
    if chat_id in checker:
        return await CallbackQuery.answer(
            _["admin_30"],
            show_alert=True,
        )
    checker.add(chat_id)
    try:
        try:
            await CallbackQuery.answer(_["admin_31"])
        except Exception:
            pass
        user_mention = CallbackQuery.from_user.mention if CallbackQuery.from_user else "Admin"
        mystic = await CallbackQuery.edit_message_text(
            text=_["admin_32"].format(user_mention),
            parse_mode=ParseMode.HTML,
        )
        head_track = playing[0]
        try:
            spd_val = float(speed)
            is_video = str(head_track.get("streamtype") or "audio") == "video"
            if not is_video:
                await StreamController.apply_audio_settings(chat_id, speed=spd_val)
                async with StreamController._lock_for(chat_id):
                    q_chk = db.get(chat_id)
                    if q_chk and q_chk[0] is head_track and isinstance(q_chk[0], dict):
                        q_chk[0]["speed"] = spd_val
            else:
                src_path = file_path
                if "vid_" in src_path or "index_" in src_path:
                    old_f = str(head_track.get("file") or "")
                    src_path, direct, _is_live = await resolve_track_source(
                        dict(head_track), is_video=True, mystic=mystic, prefer_download=True
                    )
                    if not src_path:
                        raise RuntimeError("Missing source for video speedup")
                    if direct:
                        async with StreamController._lock_for(chat_id):
                            q_chk = db.get(chat_id)
                            if q_chk and q_chk[0] is head_track and isinstance(q_chk[0], dict):
                                if old_f in config.autoclean:
                                    with contextlib.suppress(ValueError):
                                        config.autoclean.remove(old_f)
                                q_chk[0]["file"] = src_path
                await StreamController.speedup_stream(
                    chat_id,
                    src_path,
                    spd_val,
                    playing,
                )
        except Exception:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_["admin_33"], reply_markup=close_markup(_))
            return
        with contextlib.suppress(Exception):
            await mystic.edit_text(
                text=_["admin_34"].format(speed, user_mention),
                parse_mode=ParseMode.HTML,
                reply_markup=close_markup(_),
            )
    finally:
        checker.discard(chat_id)
