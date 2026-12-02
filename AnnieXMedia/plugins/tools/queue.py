# Authored By Certified Coders © 2025
import asyncio
import html
import os

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.errors import (
    ChannelPrivate,
    ChatWriteForbidden,
    FloodWait,
    MessageIdInvalid,
    MessageNotModified,
)
from pyrogram.types import CallbackQuery, InputMediaPhoto, Message

import config
from AnnieXMedia import app
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.misc import db
from AnnieXMedia.utils import ANNIEBIN, get_channeplayCB, seconds_to_min
from AnnieXMedia.utils.database import get_cmode, is_active_chat, is_music_playing
from AnnieXMedia.utils.decorators.language import language, languageCB
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import queue_back_markup, queue_markup
from config import BANNED_USERS

basic: dict[tuple[int, str], bool] = {}
_queue_timer_tasks: dict[int, asyncio.Task] = {}


def _set_basic(chat_id: int, videoid: str, val: bool) -> None:
    if len(basic) > 1000:
        basic.clear()
    basic[(chat_id, videoid)] = val


def get_image(videoid):
    if os.path.isfile(f"cache/{videoid}.png"):
        return f"cache/{videoid}.png"
    return config.YOUTUBE_IMG_URL


def get_duration(playing):
    file_path = playing[0].get("file", "")
    if "index_" in file_path or "live_" in file_path:
        return "Unknown"
    try:
        duration_seconds = int(playing[0].get("seconds", 0))
    except (ValueError, TypeError):
        return "Unknown"
    if duration_seconds == 0:
        return "Unknown"
    return "Inline"


def _resolve_queue_media(got: list):
    cur = got[0]
    file = cur.get("file", "")
    videoid = cur.get("vidid", "")
    user = cur.get("by", "User")
    title = html.escape(str(cur.get("title") or "Unknown")[:180].title())
    typo = html.escape(str(cur.get("streamtype") or "Audio").title())
    dur_mode = get_duration(got)
    if "live_" in file or "vid_" in file:
        image = get_image(videoid)
    elif "index_" in file:
        image = config.STREAM_IMG_URL
    elif videoid == "telegram":
        image = config.TELEGRAM_AUDIO_URL if typo == "Audio" else config.TELEGRAM_VIDEO_URL
    elif videoid == "soundcloud":
        image = config.SOUNCLOUD_IMG_URL
    else:
        image = get_image(videoid)
    return cur, videoid, user, title, typo, dur_mode, image


async def _run_queue_progress(chat_id: int, videoid: str, mystic, _, dur_mode: str, cplay: str) -> None:
    try:
        while True:
            await asyncio.sleep(5)
            cur_list = db.get(chat_id)
            if not cur_list or not isinstance(cur_list[0], dict):
                break
            if cur_list[0].get("vidid") != videoid:
                break
            if not basic.get((chat_id, videoid)):
                break
            if not await is_active_chat(chat_id):
                break
            if not await is_music_playing(chat_id):
                continue
            cur = cur_list[0]
            try:
                buttons = queue_markup(
                    _,
                    dur_mode,
                    cplay,
                    videoid,
                    seconds_to_min(cur.get("played", 0)),
                    cur.get("dur", "0:00"),
                )
                await mystic.edit_reply_markup(reply_markup=buttons)
            except FloodWait as fw:
                await asyncio.sleep(min(int(fw.value), 60))
            except MessageNotModified:
                pass
            except (MessageIdInvalid, ChannelPrivate, ChatWriteForbidden):
                break
            except Exception:
                break
    except asyncio.CancelledError:
        pass
    finally:
        cur_task = _queue_timer_tasks.get(chat_id)
        if cur_task is asyncio.current_task():
            _queue_timer_tasks.pop(chat_id, None)


def _start_queue_progress_task(chat_id: int, videoid: str, mystic, _, dur_mode: str, cplay: str) -> None:
    old = _queue_timer_tasks.pop(chat_id, None)
    if old and not old.done():
        old.cancel()
    if dur_mode == "Unknown":
        return
    _queue_timer_tasks[chat_id] = spawn_task(
        _run_queue_progress(chat_id, videoid, mystic, _, dur_mode, cplay),
        name=f"queue_prog_{chat_id}",
    )


@app.on_message(
    filters.command(["queue", "cqueue", "player", "cplayer", "playing", "cplaying"])
    & filters.group
    & ~BANNED_USERS
)
@capture_err
@language
async def get_queue(client, message: Message, _):
    if message.command[0][0] == "c":
        chat_id = await get_cmode(message.chat.id)
        if chat_id is None:
            return await message.reply_text(_["setting_7"])
        try:
            await app.get_chat(chat_id)
        except Exception:
            return await message.reply_text(_["cplay_4"])
        cplay = "c"
    else:
        chat_id = message.chat.id
        cplay = "g"
    if not await is_active_chat(chat_id):
        return await message.reply_text(_["general_5"])
    got = db.get(chat_id)
    if not got:
        return await message.reply_text(_["queue_2"])
    cur, videoid, user, title, typo, dur_mode, image = _resolve_queue_media(got)
    send = _["queue_6"] if dur_mode == "Unknown" else _["queue_7"]
    cap = _["queue_8"].format(app.mention, title, typo, user, send)
    upl = (
        queue_markup(_, dur_mode, cplay, videoid)
        if dur_mode == "Unknown"
        else queue_markup(
            _,
            dur_mode,
            cplay,
            videoid,
            seconds_to_min(cur.get("played", 0)),
            cur.get("dur", "0:00"),
        )
    )
    _set_basic(chat_id, videoid, True)
    try:
        mystic = await message.reply_photo(
            image,
            caption=cap,
            parse_mode=ParseMode.HTML,
            reply_markup=upl,
        )
    except Exception:
        mystic = await message.reply_text(
            cap,
            parse_mode=ParseMode.HTML,
            reply_markup=upl,
        )
    _start_queue_progress_task(chat_id, videoid, mystic, _, dur_mode, cplay)


@app.on_callback_query(filters.regex("GetTimer") & ~BANNED_USERS)
async def quite_timer(client, CallbackQuery: CallbackQuery):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass


@app.on_callback_query(filters.regex("GetQueued") & ~BANNED_USERS)
@capture_err
@languageCB
async def queued_tracks(client, CallbackQuery: CallbackQuery, _):
    if not CallbackQuery.message:
        return await CallbackQuery.answer()
    callback_data = CallbackQuery.data.strip()
    parts = callback_data.split(None, 1)
    if len(parts) < 2 or "|" not in parts[1]:
        return await CallbackQuery.answer()
    what, videoid = parts[1].split("|", 1)
    try:
        chat_id, _channel = await get_channeplayCB(_, what, CallbackQuery)
    except Exception:
        return
    if not await is_active_chat(chat_id):
        return await CallbackQuery.answer(_["general_5"], show_alert=True)
    got = db.get(chat_id)
    if not got:
        return await CallbackQuery.answer(_["queue_2"], show_alert=True)
    if len(got) == 1:
        return await CallbackQuery.answer(_["queue_5"], show_alert=True)
    await CallbackQuery.answer()
    _set_basic(chat_id, videoid, False)
    buttons = queue_back_markup(_, what)
    queue_photo_url = "https://telegra.ph//file/6f7d35131f69951c74ee5.jpg"
    med = InputMediaPhoto(
        media=queue_photo_url,
        caption=_["queue_1"],
    )
    try:
        await CallbackQuery.edit_message_media(media=med)
    except Exception:
        pass
    msg = ""
    for j, x in enumerate(got, 1):
        safe_x_title = html.escape(str(x.get("title") or "Unknown")[:120])
        safe_x_dur = html.escape(str(x.get("dur") or "0:00"))
        safe_x_by = str(x.get("by") or "User")
        if j == 1:
            msg += f'Streaming :\n\n✨ Title : {safe_x_title}\nDuration : {safe_x_dur}\nBy : {safe_x_by}\n\n'
        elif j == 2:
            msg += f'Queued :\n\n✨ Title : {safe_x_title}\nDuration : {safe_x_dur}\nBy : {safe_x_by}\n\n'
        else:
            msg += f'✨ Title : {safe_x_title}\nDuration : {safe_x_dur}\nBy : {safe_x_by}\n\n'
    if "Queued" in msg and len(msg) >= 950:
        plain_msg = msg.replace("✨", "")
        link = await ANNIEBIN(plain_msg)
        if link:
            cap_out = _["queue_3"].format(link)
        else:
            cap_out = plain_msg[:900] + "\n..."
        med = InputMediaPhoto(media=queue_photo_url, caption=cap_out, parse_mode=ParseMode.HTML)
        try:
            await CallbackQuery.edit_message_media(media=med, reply_markup=buttons)
        except Exception:
            await CallbackQuery.edit_message_caption(caption=cap_out, parse_mode=ParseMode.HTML, reply_markup=buttons)
    else:
        await asyncio.sleep(1)
        try:
            if CallbackQuery.message.photo or CallbackQuery.message.video:
                return await CallbackQuery.edit_message_caption(caption=msg, parse_mode=ParseMode.HTML, reply_markup=buttons)
            return await CallbackQuery.edit_message_text(msg, parse_mode=ParseMode.HTML, reply_markup=buttons)
        except Exception:
            return


@app.on_callback_query(filters.regex("queue_back_timer") & ~BANNED_USERS)
@capture_err
@languageCB
async def queue_back(client, CallbackQuery: CallbackQuery, _):
    if not CallbackQuery.message:
        return await CallbackQuery.answer()
    callback_data = CallbackQuery.data.strip()
    parts = callback_data.split(None, 1)
    if len(parts) < 2:
        return await CallbackQuery.answer()
    cplay = parts[1]
    try:
        chat_id, _channel = await get_channeplayCB(_, cplay, CallbackQuery)
    except Exception:
        return
    if not await is_active_chat(chat_id):
        return await CallbackQuery.answer(_["general_5"], show_alert=True)
    got = db.get(chat_id)
    if not got:
        return await CallbackQuery.answer(_["queue_2"], show_alert=True)
    await CallbackQuery.answer(_["set_cb_5"], show_alert=True)
    cur, videoid, user, title, typo, dur_mode, image = _resolve_queue_media(got)
    send = _["queue_6"] if dur_mode == "Unknown" else _["queue_7"]
    cap = _["queue_8"].format(app.mention, title, typo, user, send)
    upl = (
        queue_markup(_, dur_mode, cplay, videoid)
        if dur_mode == "Unknown"
        else queue_markup(
            _,
            dur_mode,
            cplay,
            videoid,
            seconds_to_min(cur.get("played", 0)),
            cur.get("dur", "0:00"),
        )
    )
    _set_basic(chat_id, videoid, True)

    med = InputMediaPhoto(media=image, caption=cap, parse_mode=ParseMode.HTML)
    try:
        mystic = await CallbackQuery.edit_message_media(media=med, reply_markup=upl)
    except Exception:
        mystic = CallbackQuery.message
    _start_queue_progress_task(chat_id, videoid, mystic, _, dur_mode, cplay)
