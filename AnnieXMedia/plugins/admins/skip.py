# Authored By Certified Coders © 2025
import contextlib
import html
import time
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup, LinkPreviewOptions, Message

import config
from AnnieXMedia import YouTube, app
from AnnieXMedia.core.call import StreamController, resolve_track_source, send_now_playing_card
from AnnieXMedia.core.prefetch import (
    queue_smart_autoplay_track,
    record_played_track,
    schedule_prefetch_next,
)
from AnnieXMedia.core.vc_state import schedule_snapshot_save
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import get_loop, is_autoplay, music_on, set_loop
from AnnieXMedia.utils.decorators import AdminRightsCheck
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.stream.autoclear import auto_clean
from config import BANNED_USERS


async def _send_skip_card(message: Message, photo, caption: str, markup: InlineKeyboardMarkup) -> Message:
    """Reply with stream photo card, falling back to text if Telegram rejects media."""
    try:
        return await message.reply_photo(
            photo=photo, caption=caption, parse_mode=ParseMode.HTML, reply_markup=markup
        )
    except Exception:
        return await message.reply_text(caption, parse_mode=ParseMode.HTML, reply_markup=markup)


async def _handle_empty_after_skip(
    message: Message,
    _,
    chat_id: int,
    user_mention: str,
    last_track: dict | None,
) -> list | None:
    """Switch to Smart Autoplay Radio on empty queue if enabled, else stop Voice Chat cleanly."""
    if last_track:
        ap_on = await is_autoplay(chat_id)
        if not ap_on and message.chat and message.chat.id != chat_id:
            ap_on = await is_autoplay(message.chat.id)
        if ap_on:
            await queue_smart_autoplay_track(chat_id, last_track)
            queued_now = db.get(chat_id)
            if queued_now:
                return queued_now
    with contextlib.suppress(Exception):
        await message.reply_text(
            text=_["admin_6"].format(
                user_mention, html.escape(message.chat.title or "Chat")
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )
    with contextlib.suppress(Exception):
        await StreamController.stop_stream(chat_id)
    return None


@app.on_message(
    filters.command(["skip", "cskip", "next", "cnext"], prefixes=["/", "!"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@AdminRightsCheck
async def skip(cli, message: Message, _, chat_id):
    user_mention = message.from_user.mention if message.from_user else "Admin"
    popped_items = []
    last_popped = None
    has_next = False
    err_reply = None
    loop_val = None
    if len(message.command) >= 2:
        loop_val = await get_loop(chat_id)
    async with StreamController._lock_for(chat_id):
        StreamController._mark_transition(chat_id)
        check = db.get(chat_id)
        if not check:
            err_reply = _["queue_2"]
        elif len(message.command) >= 2:
            if loop_val != 0:
                err_reply = _["admin_8"]
            else:
                state = message.command[1].strip()
                if not (state.isascii() and state.isdigit()):
                    err_reply = _["admin_9"]
                else:
                    count_skip = int(state)
                    queued_ahead = len(check) - 1
                    if queued_ahead < 1:
                        err_reply = _["admin_10"]
                    elif not (1 <= count_skip <= queued_ahead):
                        err_reply = _["admin_11"].format(queued_ahead)
                    else:
                        for _idx in range(count_skip):
                            popped = check.pop(0)
                            popped_items.append(popped)
                            last_popped = popped
                            if not check:
                                break
        else:
            last_popped = check.pop(0)
            popped_items.append(last_popped)
        has_next = bool(check)
    if err_reply:
        return await message.reply_text(err_reply)

    for p in popped_items:
        if p:
            await auto_clean(p)

    check = db.get(chat_id)
    if not has_next or not check:
        check = await _handle_empty_after_skip(
            message, _, chat_id, user_mention, last_popped
        )
        if not check:
            return

    await set_loop(chat_id, 0)
    next_track = check[0]
    queued = str(next_track.get("file") or "")
    title = str(next_track.get("title") or "Unknown").title()
    safe_title = html.escape(title)
    streamtype = next_track.get("streamtype") or "audio"
    videoid = str(next_track.get("vidid") or "")
    status = True if str(streamtype) == "video" else None
    exis = next_track.get("old_dur")
    if exis and db.get(chat_id):
        db[chat_id][0]["dur"] = exis
        db[chat_id][0]["seconds"] = next_track.get("old_second")
        db[chat_id][0]["speed_path"] = None
        db[chat_id][0]["speed"] = 1.0

    mystic = None
    if "vid_" in queued:
        mystic = await message.reply_text(_["call_7"], link_preview_options=LinkPreviewOptions(is_disabled=True))

    src, direct, _is_live = await resolve_track_source(
        check[0], is_video=bool(status), mystic=mystic, prefer_download=True
    )
    if not src:
        err_msg = _["admin_7"].format(safe_title) if "live_" in queued else _["call_6"]
        if mystic:
            with contextlib.suppress(Exception):
                await mystic.edit_text(err_msg, parse_mode=ParseMode.HTML)
        else:
            await message.reply_text(err_msg, parse_mode=ParseMode.HTML)
        from AnnieXMedia.utils.database import group_assistant

        with contextlib.suppress(Exception):
            await StreamController._abort_failed_track(await group_assistant(StreamController, chat_id), chat_id, pop_front=True)
        return

    try:
        await StreamController.skip_stream(chat_id, src, video=status, image=None)
    except Exception:
        if mystic:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_["call_6"])
        else:
            await message.reply_text(_["call_6"])
        from AnnieXMedia.utils.database import group_assistant

        with contextlib.suppress(Exception):
            await StreamController._abort_failed_track(await group_assistant(StreamController, chat_id), chat_id, pop_front=True)
        return

    await music_on(chat_id)
    if not db.get(chat_id):
        if mystic:
            with contextlib.suppress(Exception):
                await mystic.delete()
        return
    if direct and "vid_" in queued:
        db[chat_id][0]["file"] = src
    db[chat_id][0]["played"] = 0
    db[chat_id][0]["played_started_at"] = time.time()
    db[chat_id][0]["_vc_chat_id"] = chat_id
    record_played_track(chat_id, db[chat_id][0])
    schedule_snapshot_save(chat_id, force=True)
    if mystic:
        with contextlib.suppress(Exception):
            await mystic.delete()

    await send_now_playing_card(
        message.chat.id,
        db[chat_id][0],
        _,
        reply_msg=message,
    )
    schedule_prefetch_next(chat_id)
