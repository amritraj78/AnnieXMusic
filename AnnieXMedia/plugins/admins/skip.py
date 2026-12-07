# Authored By Certified Coders © 2025
import contextlib
import html
import time
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup, LinkPreviewOptions, Message

import config
from AnnieXMedia import YouTube, app
from AnnieXMedia.core.call import StreamController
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
from AnnieXMedia.utils.inline import close_markup, stream_markup
from AnnieXMedia.utils.stream.autoclear import auto_clean
from AnnieXMedia.utils.thumbnails import get_thumb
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
    if last_track and await is_autoplay(chat_id):
        await queue_smart_autoplay_track(chat_id, last_track)
        queued_now = db.get(chat_id)
        if queued_now:
            return queued_now
    with contextlib.suppress(Exception):
        await message.reply_text(
            text=_["admin_6"].format(
                user_mention, html.escape(message.chat.title or "Chat")
            ),
            reply_markup=close_markup(_),
        )
    with contextlib.suppress(Exception):
        await StreamController.stop_stream(chat_id)
    return None


@app.on_message(
    filters.command(["skip", "cskip", "next", "cnext"], prefixes=["/", "!"]) & filters.group & ~BANNED_USERS
)
@capture_err
@AdminRightsCheck
async def skip(cli, message: Message, _, chat_id):
    user_mention = message.from_user.mention if message.from_user else "Admin"
    check = None
    if not len(message.command) < 2:
        loop = await get_loop(chat_id)
        if loop != 0:
            return await message.reply_text(_["admin_8"])
        state = message.command[1].strip()
        if state.isascii() and state.isdigit():
            state = int(state)
            check = db.get(chat_id)
            if check:
                count = len(check)
                if count >= 2:
                    count = int(count - 1)
                    if 1 <= state <= count:
                        for _idx in range(state):
                            popped = None
                            try:
                                popped = check.pop(0)
                            except Exception:
                                return await message.reply_text(_["admin_12"])
                            if popped:
                                await auto_clean(popped)
                            if not check:
                                check = await _handle_empty_after_skip(
                                    message, _, chat_id, user_mention, popped
                                )
                                break
                    else:
                        return await message.reply_text(_["admin_11"].format(count))
                else:
                    return await message.reply_text(_["admin_10"])
            else:
                return await message.reply_text(_["queue_2"])
        else:
            return await message.reply_text(_["admin_9"])
    else:
        check = db.get(chat_id)
        popped = None
        try:
            if check:
                popped = check.pop(0)
            if popped:
                await auto_clean(popped)
            if not check:
                check = await _handle_empty_after_skip(
                    message, _, chat_id, user_mention, popped
                )
        except Exception:
            await _handle_empty_after_skip(message, _, chat_id, user_mention, popped)
            return

    if not check:
        return

    await set_loop(chat_id, 0)
    bot_user = getattr(app, "username", None) or config.BOT_USERNAME
    queued = check[0]["file"]
    title = (check[0]["title"]).title()
    safe_title = html.escape(title)
    safe_short_title = html.escape(title[:23])
    user = check[0]["by"]
    streamtype = check[0]["streamtype"]
    videoid = check[0]["vidid"]
    status = True if str(streamtype) == "video" else None
    db[chat_id][0]["played"] = 0
    db[chat_id][0]["played_started_at"] = time.time()
    record_played_track(chat_id, check[0])
    schedule_snapshot_save(chat_id, force=True)
    exis = (check[0]).get("old_dur")
    if exis:
        db[chat_id][0]["dur"] = exis
        db[chat_id][0]["seconds"] = check[0]["old_second"]
        db[chat_id][0]["speed_path"] = None
        db[chat_id][0]["speed"] = 1.0
    if "live_" in queued:
        n, link = await YouTube.video(videoid, True)
        if n == 0:
            return await message.reply_text(_["admin_7"].format(safe_title), parse_mode=ParseMode.HTML)
        try:
            image = await YouTube.thumbnail(videoid, True)
        except Exception:
            image = None
        try:
            await StreamController.skip_stream(chat_id, link, video=status, image=image)
        except Exception:
            return await message.reply_text(_["call_6"])
        await music_on(chat_id)
        if not db.get(chat_id):
            return
        button = stream_markup(_, chat_id)
        img = await get_thumb(videoid)
        run = await _send_skip_card(
            message,
            photo=img,
            caption=_["stream_1"].format(
                f"https://t.me/{bot_user}?start=info_{videoid}",
                safe_short_title,
                check[0]["dur"],
                user,
            ),
            markup=InlineKeyboardMarkup(button),
        )
        if db.get(chat_id):
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "tg"
    elif "vid_" in queued:
        mystic = await message.reply_text(_["call_7"], link_preview_options=LinkPreviewOptions(is_disabled=True))
        try:
            file_path, direct = await YouTube.download(
                videoid,
                mystic,
                videoid=True,
                video=status,
                title=title,
            )
        except Exception:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_["call_6"])
            return
        if not file_path:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_["call_6"])
            return
        try:
            image = await YouTube.thumbnail(videoid, True)
        except Exception:
            image = None
        try:
            await StreamController.skip_stream(chat_id, file_path, video=status, image=image)
        except Exception:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_["call_6"])
            return
        await music_on(chat_id)
        if not db.get(chat_id):
            with contextlib.suppress(Exception):
                await mystic.delete()
            return
        if direct and chat_id in db and db[chat_id]:
            db[chat_id][0]["file"] = file_path
        button = stream_markup(_, chat_id)
        img = await get_thumb(videoid)
        run = await _send_skip_card(
            message,
            photo=img,
            caption=_["stream_1"].format(
                f"https://t.me/{bot_user}?start=info_{videoid}",
                safe_short_title,
                check[0]["dur"],
                user,
            ),
            markup=InlineKeyboardMarkup(button),
        )
        if db.get(chat_id):
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "stream"
        with contextlib.suppress(Exception):
            await mystic.delete()
    elif "index_" in queued:
        try:
            await StreamController.skip_stream(chat_id, videoid, video=status)
        except Exception:
            return await message.reply_text(_["call_6"])
        await music_on(chat_id)
        if not db.get(chat_id):
            return
        button = stream_markup(_, chat_id)
        run = await _send_skip_card(
            message,
            photo=config.STREAM_IMG_URL,
            caption=_["stream_2"].format(user),
            markup=InlineKeyboardMarkup(button),
        )
        if db.get(chat_id):
            db[chat_id][0]["mystic"] = run
            db[chat_id][0]["markup"] = "tg"
    else:
        if videoid in ("telegram", "soundcloud"):
            image = None
        else:
            try:
                image = await YouTube.thumbnail(videoid, True)
            except Exception:
                image = None
        try:
            from AnnieXMedia.core.track_cache import resolve_missing_local_file

            queued = await resolve_missing_local_file(check[0] if check else None, queued)
            await StreamController.skip_stream(chat_id, queued, video=status, image=image)
        except Exception:
            return await message.reply_text(_["call_6"])
        await music_on(chat_id)
        if not db.get(chat_id):
            return
        db[chat_id][0]["played"] = 0
        db[chat_id][0]["played_started_at"] = __import__("time").time()
        if videoid == "telegram":
            button = stream_markup(_, chat_id)
            run = await _send_skip_card(
                message,
                photo=config.TELEGRAM_AUDIO_URL
                if str(streamtype) == "audio"
                else config.TELEGRAM_VIDEO_URL,
                caption=_["stream_1"].format(
                    config.SUPPORT_CHAT, safe_short_title, check[0]["dur"], user
                ),
                markup=InlineKeyboardMarkup(button),
            )
            if db.get(chat_id):
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
        elif videoid == "soundcloud":
            button = stream_markup(_, chat_id)
            run = await _send_skip_card(
                message,
                photo=config.SOUNCLOUD_IMG_URL
                if str(streamtype) == "audio"
                else config.TELEGRAM_VIDEO_URL,
                caption=_["stream_1"].format(
                    config.SUPPORT_CHAT, safe_short_title, check[0]["dur"], user
                ),
                markup=InlineKeyboardMarkup(button),
            )
            if db.get(chat_id):
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
        else:
            button = stream_markup(_, chat_id)
            img = await get_thumb(videoid)
            run = await _send_skip_card(
                message,
                photo=img,
                caption=_["stream_1"].format(
                    f"https://t.me/{bot_user}?start=info_{videoid}",
                    safe_short_title,
                    check[0]["dur"],
                    user,
                ),
                markup=InlineKeyboardMarkup(button),
            )
            if db.get(chat_id):
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "stream"
    schedule_prefetch_next(chat_id)
