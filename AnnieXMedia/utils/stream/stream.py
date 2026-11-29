# Authored By Certified Coders © 2025
import html
import os
from random import randint
from typing import Union

from pyrogram.types import InlineKeyboardMarkup

import config
from AnnieXMedia import Carbon, YouTube, app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import add_active_video_chat, is_active_chat
from AnnieXMedia.utils.exceptions import AssistantErr
from AnnieXMedia.utils.inline import aq_markup, close_markup, stream_markup
from AnnieXMedia.utils.pastebin import ANNIEBIN
from AnnieXMedia.utils.security import is_safe_http_url, sanitize_telegram_user_html
from AnnieXMedia.utils.stream.queue import put_queue, put_queue_index
from AnnieXMedia.utils.thumbnails import get_thumb
from AnnieXMedia.utils.errors import capture_internal_err


@capture_internal_err
async def stream(
    _,
    mystic,
    user_id,
    result,
    chat_id,
    user_name,
    original_chat_id,
    video: Union[bool, str] = None,
    streamtype: Union[bool, str] = None,
    spotify: Union[bool, str] = None,
    forceplay: Union[bool, str] = None,
) -> None:
    if not result:
        return

    forceplay = bool(forceplay)
    is_video = bool(video)
    safe_user = sanitize_telegram_user_html(user_name)
    bot_user = getattr(app, "username", None) or config.BOT_USERNAME

    if forceplay:
        await StreamController.force_stop_stream(chat_id)

    if streamtype == "playlist":
        msg = f"{_['play_19']}\n\n"
        count = 0
        position = 0
        failed_downloads = 0

        for search in result:
            if count >= config.PLAYLIST_FETCH_LIMIT:
                break
            try:
                title, duration_min, duration_sec, thumbnail, vidid = await YouTube.details(
                    search, videoid=search
                )
            except Exception:
                continue

            if str(duration_min) == "None":
                continue
            if duration_sec and duration_sec > config.DURATION_LIMIT:
                continue

            if await is_active_chat(chat_id):
                await put_queue(
                    chat_id,
                    original_chat_id,
                    f"vid_{vidid}",
                    title,
                    duration_min,
                    safe_user,
                    vidid,
                    user_id,
                    "video" if is_video else "audio",
                )
                position = max(len(db.get(chat_id) or []) - 1, 0)
                count += 1
                msg += f"{count}. {title[:70]}\n"
                msg += f"{_['play_20']} {position}\n\n"
            else:
                if not forceplay:
                    db[chat_id] = []
                try:
                    file_path, direct = await YouTube.download(
                        vidid, mystic, video=is_video, videoid=vidid, title=title
                    )
                except Exception:
                    failed_downloads += 1
                    continue
                if not file_path:
                    failed_downloads += 1
                    continue

                await StreamController.join_call(
                    chat_id,
                    original_chat_id,
                    file_path,
                    video=is_video,
                    image=thumbnail,
                )
                await put_queue(
                    chat_id,
                    original_chat_id,
                    file_path if direct else f"vid_{vidid}",
                    title,
                    duration_min,
                    safe_user,
                    vidid,
                    user_id,
                    "video" if is_video else "audio",
                    forceplay=forceplay,
                )
                img = await get_thumb(vidid)
                button = stream_markup(_, chat_id)
                stream_text = _["stream_1"].format(
                    f"https://t.me/{bot_user}?start=info_{vidid}",
                    html.escape(title[:23]),
                    duration_min,
                    safe_user,
                )
                try:
                    run = await app.send_photo(
                        original_chat_id,
                        photo=img,
                        caption=stream_text,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                except Exception:
                    run = await app.send_message(
                        original_chat_id,
                        text=stream_text,
                        reply_markup=InlineKeyboardMarkup(button),
                    )
                if chat_id in db and db[chat_id]:
                    db[chat_id][0]["mystic"] = run
                    db[chat_id][0]["markup"] = "stream"

        if count == 0:
            if failed_downloads > 0 and not await is_active_chat(chat_id):
                raise AssistantErr(_["play_14"])
            return
        link = await ANNIEBIN(msg)
        lines = msg.count("\n")
        car = os.linesep.join(msg.split(os.linesep)[:17]) if lines >= 17 else msg
        try:
            carbon = await Carbon.generate(car, randint(100, 10000000))
            playlist_photo = carbon
        except Exception:
            playlist_photo = config.PLAYLIST_IMG_URL
        upl = close_markup(_)
        final_position = len(db.get(chat_id) or []) - 1
        if final_position < 0:
            final_position = 0
        try:
            return await app.send_photo(
                original_chat_id,
                photo=playlist_photo,
                caption=_["play_21"].format(final_position, link or "N/A"),
                reply_markup=upl,
            )
        except Exception:
            return await app.send_message(
                original_chat_id,
                text=_["play_21"].format(final_position, link or "N/A"),
                reply_markup=upl,
            )

    elif streamtype == "youtube":
        link = result["link"]
        vidid = result["vidid"]
        title = (result["title"]).title()
        duration_min = result["duration_min"]
        thumbnail = result["thumb"]

        try:
            file_path, direct = await YouTube.download(
                vidid, mystic, video=is_video, videoid=vidid, title=title
            )
        except Exception:
            raise AssistantErr(_["play_14"])
        if not file_path:
            raise AssistantErr(_["play_14"])

        if await is_active_chat(chat_id):
            await put_queue(
                chat_id,
                original_chat_id,
                file_path if direct else f"vid_{vidid}",
                title,
                duration_min,
                safe_user,
                vidid,
                user_id,
                "video" if is_video else "audio",
            )
            position = max(len(db.get(chat_id) or []) - 1, 0)
            button = aq_markup(_, chat_id)
            await app.send_message(
                chat_id=original_chat_id,
                text=_["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                reply_markup=InlineKeyboardMarkup(button),
            )
        else:
            if not forceplay:
                db[chat_id] = []
            await StreamController.join_call(
                chat_id,
                original_chat_id,
                file_path,
                video=is_video,
                image=thumbnail,
            )
            await put_queue(
                chat_id,
                original_chat_id,
                file_path if direct else f"vid_{vidid}",
                title,
                duration_min,
                safe_user,
                vidid,
                user_id,
                "video" if is_video else "audio",
                forceplay=forceplay,
            )
            img = await get_thumb(vidid)
            button = stream_markup(_, chat_id)
            stream_caption = _["stream_1"].format(
                f"https://t.me/{bot_user}?start=info_{vidid}",
                html.escape(title[:23]),
                duration_min,
                safe_user,
            )
            try:
                run = await app.send_photo(
                    original_chat_id,
                    photo=img,
                    caption=stream_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await app.send_message(
                    original_chat_id,
                    text=stream_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            if chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "stream"

    elif streamtype == "soundcloud":
        file_path = result["filepath"]
        title = result["title"]
        duration_min = result["duration_min"]
        if not file_path:
            raise AssistantErr(_["play_14"])

        if await is_active_chat(chat_id):
            await put_queue(
                chat_id,
                original_chat_id,
                file_path,
                title,
                duration_min,
                safe_user,
                streamtype,
                user_id,
                "audio",
            )
            position = max(len(db.get(chat_id) or []) - 1, 0)
            button = aq_markup(_, chat_id)
            await app.send_message(
                chat_id=original_chat_id,
                text=_["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                reply_markup=InlineKeyboardMarkup(button),
            )
        else:
            if not forceplay:
                db[chat_id] = []
            await StreamController.join_call(chat_id, original_chat_id, file_path, video=False)
            await put_queue(
                chat_id,
                original_chat_id,
                file_path,
                title,
                duration_min,
                safe_user,
                streamtype,
                user_id,
                "audio",
                forceplay=forceplay,
            )
            button = stream_markup(_, chat_id)
            sc_caption = _["stream_1"].format(
                config.SUPPORT_CHAT, html.escape(title[:23]), duration_min, safe_user
            )
            try:
                run = await app.send_photo(
                    original_chat_id,
                    photo=config.SOUNCLOUD_IMG_URL,
                    caption=sc_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await app.send_message(
                    original_chat_id,
                    text=sc_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            if chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"

    elif streamtype == "telegram":
        file_path = result["path"]
        link = result["link"]
        title = (result["title"]).title()
        duration_min = result["dur"]
        if not file_path:
            raise AssistantErr(_["play_14"])

        if await is_active_chat(chat_id):
            await put_queue(
                chat_id,
                original_chat_id,
                file_path,
                title,
                duration_min,
                safe_user,
                streamtype,
                user_id,
                "video" if is_video else "audio",
            )
            position = max(len(db.get(chat_id) or []) - 1, 0)
            button = aq_markup(_, chat_id)
            await app.send_message(
                chat_id=original_chat_id,
                text=_["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                reply_markup=InlineKeyboardMarkup(button),
            )
        else:
            if not forceplay:
                db[chat_id] = []
            await StreamController.join_call(chat_id, original_chat_id, file_path, video=is_video)
            await put_queue(
                chat_id,
                original_chat_id,
                file_path,
                title,
                duration_min,
                safe_user,
                streamtype,
                user_id,
                "video" if is_video else "audio",
                forceplay=forceplay,
            )
            if is_video:
                await add_active_video_chat(chat_id)
            button = stream_markup(_, chat_id)
            tg_caption = _["stream_1"].format(link, html.escape(title[:23]), duration_min, safe_user)
            try:
                run = await app.send_photo(
                    original_chat_id,
                    photo=config.TELEGRAM_VIDEO_URL if is_video else config.TELEGRAM_AUDIO_URL,
                    caption=tg_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await app.send_message(
                    original_chat_id,
                    text=tg_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            if chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"

    elif streamtype == "live":
        link = result["link"]
        vidid = result["vidid"]
        title = (result["title"]).title()
        thumbnail = result["thumb"]
        duration_min = "Live Track"

        if await is_active_chat(chat_id):
            await put_queue(
                chat_id,
                original_chat_id,
                f"live_{vidid}",
                title,
                duration_min,
                safe_user,
                vidid,
                user_id,
                "video" if is_video else "audio",
            )
            position = max(len(db.get(chat_id) or []) - 1, 0)
            button = aq_markup(_, chat_id)
            await app.send_message(
                chat_id=original_chat_id,
                text=_["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                reply_markup=InlineKeyboardMarkup(button),
            )
        else:
            if not forceplay:
                db[chat_id] = []
            n, file_path = await YouTube.video(link)
            if n == 0:
                raise AssistantErr(_["str_3"])
            if not file_path:
                raise AssistantErr(_["play_14"])

            await StreamController.join_call(
                chat_id,
                original_chat_id,
                file_path,
                video=is_video,
                image=thumbnail or None,
            )
            await put_queue(
                chat_id,
                original_chat_id,
                f"live_{vidid}",
                title,
                duration_min,
                safe_user,
                vidid,
                user_id,
                "video" if is_video else "audio",
                forceplay=forceplay,
            )
            img = await get_thumb(vidid)
            button = stream_markup(_, chat_id)
            live_caption = _["stream_1"].format(
                f"https://t.me/{bot_user}?start=info_{vidid}",
                html.escape(title[:23]),
                duration_min,
                safe_user,
            )
            try:
                run = await app.send_photo(
                    original_chat_id,
                    photo=img,
                    caption=live_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await app.send_message(
                    original_chat_id,
                    text=live_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            if chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"

    elif streamtype == "index":
        link = str(result or "").strip()
        if not await is_safe_http_url(link):
            raise AssistantErr("Unsupported or unsafe stream URL.")
        title = "ɪɴᴅᴇx ᴏʀ ᴍ3ᴜ8 ʟɪɴᴋ"
        duration_min = "00:00"

        if await is_active_chat(chat_id):
            await put_queue_index(
                chat_id,
                original_chat_id,
                "index_url",
                title,
                duration_min,
                safe_user,
                link,
                "video" if is_video else "audio",
            )
            position = max(len(db.get(chat_id) or []) - 1, 0)
            button = aq_markup(_, chat_id)
            await mystic.edit_text(
                text=_["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                reply_markup=InlineKeyboardMarkup(button),
            )
        else:
            if not forceplay:
                db[chat_id] = []
            await StreamController.join_call(
                chat_id,
                original_chat_id,
                link,
                video=is_video,
            )
            await put_queue_index(
                chat_id,
                original_chat_id,
                "index_url",
                title,
                duration_min,
                safe_user,
                link,
                "video" if is_video else "audio",
                forceplay=forceplay,
            )
            button = stream_markup(_, chat_id)
            idx_caption = _["stream_2"].format(safe_user)
            try:
                run = await app.send_photo(
                    original_chat_id,
                    photo=config.STREAM_IMG_URL,
                    caption=idx_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            except Exception:
                run = await app.send_message(
                    original_chat_id,
                    text=idx_caption,
                    reply_markup=InlineKeyboardMarkup(button),
                )
            if chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
            try:
                await mystic.delete()
            except Exception:
                pass
