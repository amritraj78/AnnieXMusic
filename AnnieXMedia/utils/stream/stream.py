# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
from random import randint
from typing import Optional, Union

from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup

import config
from AnnieXMedia import Carbon, YouTube, app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.core.party_sync import (
    is_track_blocked_for_chat,
    register_and_clean_previous_card,
    schedule_mirror_event,
    schedule_quest_action,
)
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import add_active_video_chat, is_active_chat
from AnnieXMedia.utils.exceptions import AssistantErr
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.inline import aq_markup, close_markup, stream_markup
from AnnieXMedia.utils.pastebin import ANNIEBIN
from AnnieXMedia.utils.security import is_safe_http_url, sanitize_telegram_user_html
from AnnieXMedia.utils.stream.queue import check_queue_constraints, put_queue, put_queue_index
from AnnieXMedia.utils.thumbnails import get_thumb
from AnnieXMedia.utils.errors import capture_internal_err


async def _send_now_playing(
    original_chat_id: int,
    photo: str,
    caption: str,
    buttons: list,
):
    """Send photo Now Playing card with automatic text fallback if media upload fails."""
    markup = InlineKeyboardMarkup(buttons)
    try:
        msg = await app.send_photo(
            original_chat_id,
            photo=photo,
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=markup,
        )
        spawn_task(register_and_clean_previous_card(original_chat_id, msg), name=f"clean_np_{original_chat_id}")
        return msg
    except Exception:
        with contextlib.suppress(Exception):
            msg = await app.send_message(
                original_chat_id,
                text=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
            spawn_task(register_and_clean_previous_card(original_chat_id, msg), name=f"clean_np_{original_chat_id}")
            return msg
    return None


async def _safe_send_queued(
    original_chat_id: int,
    text: str,
    buttons: list,
) -> None:
    """Best-effort queued track confirmation without crashing active playback."""
    with contextlib.suppress(Exception):
        await app.send_message(
            chat_id=original_chat_id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(buttons),
        )


def _safe_dur_sec(duration_min: Union[str, int, None]) -> int:
    try:
        return max(0, int(time_to_seconds(str(duration_min or "0:00"))))
    except Exception:
        return 0


async def _enforce_clean_filter(original_chat_id: int, title: str, duration_min, is_privileged: bool) -> None:
    if is_privileged:
        return
    blocked_kw = await is_track_blocked_for_chat(original_chat_id, title, _safe_dur_sec(duration_min))
    if blocked_kw:
        raise AssistantErr(f"🚫 ᴛʀᴀᴄᴋ ʙʟᴏᴄᴋᴇᴅ ʙʏ ɢʀᴏᴜᴘ ᴄʟᴇᴀɴ ғɪʟᴛᴇʀ (<code>{html.escape(blocked_kw)}</code>).")


_STREAM_LOCKS: dict[int, asyncio.Lock] = {}


def _stream_lock_for(chat_id: int) -> asyncio.Lock:
    if len(_STREAM_LOCKS) > 512:
        for k in list(_STREAM_LOCKS.keys()):
            if not _STREAM_LOCKS[k].locked():
                _STREAM_LOCKS.pop(k, None)
    return _STREAM_LOCKS.setdefault(int(chat_id), asyncio.Lock())


def _with_dedication(caption: str, extra: Optional[dict]) -> str:
    ded = str((extra or {}).get("dedication") or "").strip() if isinstance(extra, dict) else ""
    if not ded:
        return caption
    return f"{caption}\n\n💝 <b>ᴅᴇᴅɪᴄᴀᴛᴇᴅ :</b> {ded}"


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
    extra: Optional[dict] = None,
) -> None:
    if not result:
        return

    forceplay = bool(forceplay)
    is_video = bool(video)
    safe_user = sanitize_telegram_user_html(user_name)
    bot_user = getattr(app, "username", None) or config.BOT_USERNAME

    is_privileged = (user_id in SUDOERS) or (
        user_id in (config.adminlist.get(original_chat_id) or [])
    )
    await check_queue_constraints(
        chat_id,
        user_id,
        bypass_fairqueue=is_privileged,
        forceplay=forceplay,
    )

    if forceplay and streamtype != "youtube":
        await StreamController.force_stop_stream(chat_id)

    if streamtype == "playlist":
        msg = f"{_['play_19']}\n\n"
        count = 0
        total_added = 0
        position = 0
        failed_downloads = 0

        candidates = list(result[: config.PLAYLIST_FETCH_LIMIT])
        pl_sem = asyncio.Semaphore(6)

        async def _resolve_pl(q_item):
            async with pl_sem:
                return await YouTube.details(q_item, videoid=(None if spotify else q_item))

        resolved_list = await asyncio.gather(
            *(_resolve_pl(search) for search in candidates),
            return_exceptions=True,
        )

        for res_item in resolved_list:
            if total_added >= config.PLAYLIST_FETCH_LIMIT:
                break
            if isinstance(res_item, Exception):
                continue
            title, duration_min, duration_sec, thumbnail, vidid = res_item

            if str(duration_min) == "None":
                continue
            if duration_sec and duration_sec > config.DURATION_LIMIT:
                continue
            if not is_privileged and await is_track_blocked_for_chat(
                original_chat_id, title, duration_sec
            ):
                continue

            async with _stream_lock_for(chat_id):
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
                    total_added += 1
                    msg += f"{count}. {title[:70]}\n"
                    msg += f"{_['play_20']} {position}\n\n"
                else:
                    if not forceplay:
                        db[chat_id] = []
                    try:
                        file_path, direct = await YouTube.download(
                            vidid, mystic, video=is_video, videoid=vidid, title=title, is_live=False
                        )
                    except Exception:
                        failed_downloads += 1
                        continue
                    if not file_path:
                        failed_downloads += 1
                        continue

                    thumb_task = asyncio.create_task(
                        get_thumb(vidid, meta={"title": title, "duration": duration_min, "thumb": thumbnail})
                    )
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
                    total_added += 1
                    img = await thumb_task
                    button = stream_markup(_, chat_id)
                    stream_text = _["stream_1"].format(
                        f"https://t.me/{bot_user}?start=info_{vidid}",
                        html.escape(title[:23]),
                        duration_min,
                        safe_user,
                    )
                    run = await _send_now_playing(original_chat_id, img, stream_text, button)
                    if run and chat_id in db and db[chat_id]:
                        db[chat_id][0]["mystic"] = run
                        db[chat_id][0]["markup"] = "stream"

        if count == 0:
            if failed_downloads > 0 and not await is_active_chat(chat_id):
                raise AssistantErr(_["play_14"])
            return
        lines = msg.count("\n")
        car = os.linesep.join(msg.split(os.linesep)[:17]) if lines >= 17 else msg
        bin_res, carb_res = await asyncio.gather(
            ANNIEBIN(msg),
            Carbon.generate(car, randint(100, 10000000)),
            return_exceptions=True,
        )
        link = bin_res if isinstance(bin_res, str) and bin_res.startswith(("http://", "https://")) else None
        carbon = carb_res if isinstance(carb_res, str) else None
        playlist_photo = carbon or config.PLAYLIST_IMG_URL
        upl = close_markup(_)
        final_position = max((len(db.get(chat_id) or []) - 1), 0)
        summary_txt = (
            _["play_21"].format(final_position, html.escape(link))
            if link
            else f"ᴀᴅᴅᴇᴅ {final_position} ᴛʀᴀᴄᴋs ᴛᴏ ǫᴜᴇᴜᴇ."
        )
        try:
            return await app.send_photo(
                original_chat_id,
                photo=playlist_photo,
                caption=summary_txt,
                parse_mode=ParseMode.HTML,
                reply_markup=upl,
            )
        except Exception:
            with contextlib.suppress(Exception):
                return await app.send_message(
                    original_chat_id,
                    text=summary_txt,
                    parse_mode=ParseMode.HTML,
                    reply_markup=upl,
                )
            return None
        finally:
            if carbon and os.path.isfile(carbon):
                with contextlib.suppress(OSError):
                    await asyncio.to_thread(os.remove, carbon)

    elif streamtype == "youtube":
        link = result["link"]
        vidid = result["vidid"]
        title = (result["title"]).title()
        duration_min = result["duration_min"]
        thumbnail = result["thumb"]

        await _enforce_clean_filter(original_chat_id, title, duration_min, is_privileged)

        merged_extra = dict(extra) if isinstance(extra, dict) else {}
        if thumbnail:
            merged_extra["thumb"] = thumbnail

        try:
            file_path, direct = await YouTube.download(
                vidid, mystic, video=is_video, videoid=vidid, title=title, is_live=False
            )
        except Exception:
            raise AssistantErr(_["play_14"])
        if not file_path:
            raise AssistantErr(_["play_14"])

        if forceplay:
            await StreamController.force_stop_stream(chat_id)

        async with _stream_lock_for(chat_id):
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
                    extra=merged_extra,
                )
                schedule_quest_action(user_id, "play", user_name)
                position = (
                    1
                    if (isinstance(extra, dict) and extra.get("insert_next") and len(db.get(chat_id) or []) > 1)
                    else max(len(db.get(chat_id) or []) - 1, 0)
                )
                button = aq_markup(_, chat_id)
                await _safe_send_queued(
                    original_chat_id,
                    _with_dedication(
                        _["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                        extra,
                    ),
                    button,
                )
            else:
                if not forceplay:
                    db[chat_id] = []
                thumb_task = asyncio.create_task(
                    get_thumb(vidid, meta={"title": title, "duration": duration_min, "thumb": thumbnail})
                )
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
                    extra=merged_extra,
                )
                schedule_quest_action(user_id, "play", user_name)
                if db.get(chat_id):
                    schedule_mirror_event(chat_id, "play", db[chat_id][0])
                img = await thumb_task
                button = stream_markup(_, chat_id)
                stream_caption = _with_dedication(
                    _["stream_1"].format(
                        f"https://t.me/{bot_user}?start=info_{vidid}",
                        html.escape(title[:23]),
                        duration_min,
                        safe_user,
                    ),
                    extra,
                )
                run = await _send_now_playing(original_chat_id, img, stream_caption, button)
                if run and chat_id in db and db[chat_id]:
                    db[chat_id][0]["mystic"] = run
                    db[chat_id][0]["markup"] = "stream"

    elif streamtype == "soundcloud":
        file_path = result["filepath"]
        title = result["title"]
        duration_min = result["duration_min"]
        if not file_path:
            raise AssistantErr(_["play_14"])
        await _enforce_clean_filter(original_chat_id, title, duration_min, is_privileged)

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
            await _safe_send_queued(
                original_chat_id,
                _["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                button,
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
            run = await _send_now_playing(
                original_chat_id, config.SOUNCLOUD_IMG_URL, sc_caption, button
            )
            if run and chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"

    elif streamtype == "telegram":
        file_path = result["path"]
        link = result["link"]
        title = (result["title"]).title()
        duration_min = result["dur"]
        if not file_path:
            raise AssistantErr(_["play_14"])
        await _enforce_clean_filter(original_chat_id, title, duration_min, is_privileged)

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
            await _safe_send_queued(
                original_chat_id,
                _["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                button,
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
            run = await _send_now_playing(
                original_chat_id,
                config.TELEGRAM_VIDEO_URL if is_video else config.TELEGRAM_AUDIO_URL,
                tg_caption,
                button,
            )
            if run and chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"

    elif streamtype == "live":
        link = result["link"]
        vidid = result["vidid"]
        title = (result["title"]).title()
        thumbnail = result["thumb"]
        duration_min = "Live Track"

        await _enforce_clean_filter(original_chat_id, title, duration_min, is_privileged)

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
            await _safe_send_queued(
                original_chat_id,
                _["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                button,
            )
        else:
            if not forceplay:
                db[chat_id] = []
            n, file_path = await YouTube.video(link)
            if n == 0:
                raise AssistantErr(_["str_3"])
            if not file_path:
                raise AssistantErr(_["play_14"])

            thumb_task = asyncio.create_task(
                get_thumb(vidid, meta={"title": title, "duration": duration_min, "thumb": thumbnail})
            )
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
            img = await thumb_task
            button = stream_markup(_, chat_id)
            live_caption = _["stream_1"].format(
                f"https://t.me/{bot_user}?start=info_{vidid}",
                html.escape(title[:23]),
                duration_min,
                safe_user,
            )
            run = await _send_now_playing(original_chat_id, img, live_caption, button)
            if run and chat_id in db and db[chat_id]:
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
            with contextlib.suppress(Exception):
                await mystic.edit_text(
                    text=_["queue_4"].format(position, html.escape(title[:27]), duration_min, safe_user),
                    parse_mode=ParseMode.HTML,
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
            run = await _send_now_playing(
                original_chat_id, config.STREAM_IMG_URL, idx_caption, button
            )
            if run and chat_id in db and db[chat_id]:
                db[chat_id][0]["mystic"] = run
                db[chat_id][0]["markup"] = "tg"
            try:
                await mystic.delete()
            except Exception:
                pass
