# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import random
import re
import string

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait, RandomIdDuplicate
from pyrogram.types import InlineKeyboardMarkup, InputMediaPhoto, Message

import config
from config import AYU, BANNED_USERS, lyrical
from AnnieXMedia import Apple, Resso, SoundCloud, Spotify, Telegram, YouTube, app
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.plugins.admins.djmode import maybe_submit_dj_request
from AnnieXMedia.utils import time_to_seconds
from AnnieXMedia.utils.channelplay import get_channeplayCB
from AnnieXMedia.utils.decorators.language import languageCB
from AnnieXMedia.utils.decorators.play import PlayWrapper
from AnnieXMedia.utils.errors import capture_err, capture_callback_err
from AnnieXMedia.utils.formatters import formats
from AnnieXMedia.utils.inline import (
    botplaylist_markup,
    livestream_markup,
    playlist_markup,
    slider_markup,
    track_markup,
)
from AnnieXMedia.utils.logger import play_logs
from AnnieXMedia.utils.security import is_safe_http_url
from AnnieXMedia.utils.stream.stream import stream

_AUDIO_DOC_EXTS = ("mp3", "m4a", "ogg", "opus", "wav", "flac", "aac")


def _fmt_err_reason(prefix: str, exc: BaseException) -> str:
    return f"{prefix}\nʀᴇᴀsᴏɴ: {html.escape(redact_secrets(str(exc))[:300])}"


@app.on_message(
    filters.command(
        [
            "play",
            "vplay",
            "cplay",
            "cvplay",
            "playforce",
            "vplayforce",
            "cplayforce",
            "cvplayforce",
        ]
    )
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@PlayWrapper
async def play_command(
    client,
    message: Message,
    _,
    chat_id,
    video,
    channel,
    playmode,
    url,
    fplay,
):
    safe_chan = html.escape(str(channel)) if channel else ""
    load_text = _["play_2"].format(safe_chan) if safe_chan else random.choice(AYU)
    try:
        mystic = await message.reply_text(load_text, parse_mode=ParseMode.HTML)
    except FloodWait as e:
        await asyncio.sleep(min(int(e.value), 10))
        mystic = await message.reply_text(load_text, parse_mode=ParseMode.HTML)
    except RandomIdDuplicate:
        mystic = await app.send_message(message.chat.id, load_text, parse_mode=ParseMode.HTML)

    plist_id, plist_type, spotify, slider = None, None, None, None
    internal_type, log_label = None, None
    user_id = message.from_user.id if message.from_user else message.chat.id
    user_name = (
        message.from_user.first_name
        if message.from_user and message.from_user.first_name
        else (message.chat.title or "Admin")
    )
    requester_mention = (
        message.from_user.mention if message.from_user else html.escape(user_name)
    )

    audio_telegram = (
        (message.reply_to_message.audio or message.reply_to_message.voice)
        if message.reply_to_message
        else None
    )

    if audio_telegram:
        audio_size = getattr(audio_telegram, "file_size", 0) or 0
        audio_dur = getattr(audio_telegram, "duration", 0) or 0
        if audio_size > config.TG_AUDIO_FILESIZE_LIMIT:
            return await mystic.edit_text(_["play_5"])

        if audio_dur > config.DURATION_LIMIT:
            return await mystic.edit_text(
                _["play_6"].format(config.DURATION_LIMIT_MIN, app.mention),
                parse_mode=ParseMode.HTML,
            )

        file_path = await Telegram.get_filepath(audio=audio_telegram)
        downloaded = await Telegram.download(_, message, mystic, file_path)
        if downloaded:
            message_link = await Telegram.get_link(message.reply_to_message or message)
            file_name = await Telegram.get_filename(audio_telegram, audio=True)
            dur = await Telegram.get_duration(audio_telegram, file_path)

            details = {
                "title": file_name,
                "link": message_link,
                "path": file_path,
                "dur": dur,
            }

            try:
                internal_type = "telegram"
                if not fplay:
                    req_id = await maybe_submit_dj_request(
                        vc_chat_id=chat_id,
                        original_chat_id=message.chat.id,
                        user_id=user_id,
                        user_name=user_name,
                        details=details,
                        streamtype=internal_type,
                    )
                    if req_id:
                        return await mystic.edit_text(
                            "🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ sᴜʙᴍɪᴛᴛᴇᴅ!</b>\n<i>ᴡᴀɪᴛɪɴɢ ғᴏʀ ᴀɴ ᴀᴅᴍɪɴ ᴛᴏ ✅ ᴀᴘᴘʀᴏᴠᴇ ɪɴ ᴄʜᴀᴛ.</i>",
                            parse_mode=ParseMode.HTML,
                        )
                await stream(
                    _,
                    mystic,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    message.chat.id,
                    streamtype=internal_type,
                    forceplay=bool(fplay),
                )
            except Exception as e:
                err = (
                    str(e)
                    if type(e).__name__ == "AssistantErr"
                    else _["general_2"].format(type(e).__name__)
                )
                return await mystic.edit_text(err, parse_mode=ParseMode.HTML)

            caption_query = message.reply_to_message.caption or "—"
            await play_logs(message, streamtype="Telegram [Audio]", query=caption_query)
            with contextlib.suppress(Exception):
                await mystic.delete()
            return
        return

    video_telegram = (
        (message.reply_to_message.video or message.reply_to_message.document)
        if message.reply_to_message
        else None
    )

    if video_telegram:
        doc_is_audio = False
        if message.reply_to_message.document:
            ext = (getattr(video_telegram, "file_name", None) or "").rsplit(".", 1)[-1].lower()
            if ext in _AUDIO_DOC_EXTS:
                doc_is_audio = True
            elif ext not in formats:
                return await mystic.edit_text(
                    _["play_7"].format(" | ".join(formats))
                )

        size_limit = config.TG_AUDIO_FILESIZE_LIMIT if doc_is_audio else config.TG_VIDEO_FILESIZE_LIMIT
        if (getattr(video_telegram, "file_size", 0) or 0) > size_limit:
            return await mystic.edit_text(_["play_5"] if doc_is_audio else _["play_8"])

        vid_dur = getattr(video_telegram, "duration", 0) or 0
        if vid_dur and vid_dur > config.DURATION_LIMIT:
            return await mystic.edit_text(
                _["play_6"].format(config.DURATION_LIMIT_MIN, app.mention),
                parse_mode=ParseMode.HTML,
            )

        file_path = await (
            Telegram.get_filepath(audio=video_telegram)
            if doc_is_audio
            else Telegram.get_filepath(video=video_telegram)
        )
        downloaded = await Telegram.download(_, message, mystic, file_path)
        if downloaded:
            message_link = await Telegram.get_link(message.reply_to_message or message)
            file_name = await Telegram.get_filename(video_telegram, audio=doc_is_audio)
            dur = await Telegram.get_duration(video_telegram, file_path)

            details = {
                "title": file_name,
                "link": message_link,
                "path": file_path,
                "dur": dur,
            }

            try:
                internal_type = "telegram"
                if not fplay:
                    req_id = await maybe_submit_dj_request(
                        vc_chat_id=chat_id,
                        original_chat_id=message.chat.id,
                        user_id=user_id,
                        user_name=user_name,
                        details=details,
                        streamtype=internal_type,
                        video=(not doc_is_audio),
                    )
                    if req_id:
                        return await mystic.edit_text(
                            "🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ sᴜʙᴍɪᴛᴛᴇᴅ!</b>\n<i>ᴡᴀɪᴛɪɴɢ ғᴏʀ ᴀɴ ᴀᴅᴍɪɴ ᴛᴏ ✅ ᴀᴘᴘʀᴏᴠᴇ ɪɴ ᴄʜᴀᴛ.</i>",
                            parse_mode=ParseMode.HTML,
                        )
                await stream(
                    _,
                    mystic,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    message.chat.id,
                    video=(not doc_is_audio),
                    streamtype=internal_type,
                    forceplay=bool(fplay),
                )
            except Exception as e:
                err = (
                    str(e)
                    if type(e).__name__ == "AssistantErr"
                    else _["general_2"].format(type(e).__name__)
                )
                return await mystic.edit_text(err, parse_mode=ParseMode.HTML)

            caption_query = message.reply_to_message.caption or "—"
            await play_logs(
                message,
                streamtype="Telegram [Audio]" if doc_is_audio else "Telegram [Video]",
                query=caption_query,
            )
            with contextlib.suppress(Exception):
                await mystic.delete()
            return
        return

    if url:
        if await YouTube.exists(url):
            if "playlist" in url:
                try:
                    details = await YouTube.playlist(
                        url, config.PLAYLIST_FETCH_LIMIT, user_id
                    )
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)
                if not details:
                    return await mystic.edit_text(_["play_3"], parse_mode=ParseMode.HTML)

                plist_type = "yt"
                if "list=" in url:
                    plist_id = url.split("list=", 1)[1].split("&", 1)[0]
                elif "=" in url:
                    plist_id = url.split("=", 1)[1].split("&", 1)[0]
                else:
                    plist_id = url
                img = config.PLAYLIST_IMG_URL
                cap = _["play_9"]
                internal_type = "playlist"
                log_label = "Youtube playlist"

            else:
                try:
                    details, track_id = await YouTube.track(url)
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)

                img = details["thumb"]
                cap = _["play_10"].format(html.escape(str(details["title"])), details["duration_min"])
                u = url.lower()
                internal_type = "youtube"
                log_label = "Youtube shorts" if "youtube.com/shorts/" in u else "Youtube Track"

        elif await Spotify.valid(url):
            spotify = True
            if not config.SPOTIFY_CLIENT_ID or not config.SPOTIFY_CLIENT_SECRET:
                return await mystic.edit_text(
                    "»  sᴘᴏᴛɪғʏ ɪs ɴᴏᴛ sᴜᴘᴘᴏʀᴛᴇᴅ ʏᴇᴛ.\n\nᴘʟᴇᴀsᴇ ᴛʀʏ ᴀɢᴀɪɴ ʟᴀᴛᴇʀ."
                )

            if "track" in url:
                try:
                    details, track_id = await Spotify.track(url)
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)
                if not details or not track_id:
                    return await mystic.edit_text(_["play_3"])

                img = details["thumb"]
                cap = _["play_10"].format(html.escape(str(details["title"])), details["duration_min"])
                internal_type = "youtube"
                log_label = "Spotify Track"

            elif "playlist" in url:
                try:
                    details, plist_id = await Spotify.playlist(url)
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)
                if not details or not plist_id:
                    return await mystic.edit_text(_["play_3"])

                plist_type = "spplay"
                img = config.SPOTIFY_PLAYLIST_IMG_URL
                cap = _["play_11"].format(app.mention, requester_mention)
                internal_type = "playlist"
                log_label = "Spotify playlist"

            elif "album" in url:
                try:
                    details, plist_id = await Spotify.album(url)
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)
                if not details or not plist_id:
                    return await mystic.edit_text(_["play_3"])

                plist_type = "spalbum"
                img = config.SPOTIFY_ALBUM_IMG_URL
                cap = _["play_11"].format(app.mention, requester_mention)
                internal_type = "playlist"
                log_label = "Spotify album"

            elif "artist" in url:
                try:
                    details, plist_id = await Spotify.artist(url)
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)
                if not details or not plist_id:
                    return await mystic.edit_text(_["play_3"])

                plist_type = "spartist"
                img = config.SPOTIFY_ARTIST_IMG_URL
                cap = _["play_11"].format(app.mention, requester_mention)
                internal_type = "playlist"
                log_label = "Spotify artist"

            else:
                return await mystic.edit_text(_["play_15"])

        elif await Apple.valid(url):
            if "album" in url or "/song/" in url:
                try:
                    details, track_id = await Apple.track(url)
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)
                if not details or not track_id:
                    return await mystic.edit_text(_["play_3"])

                img = details["thumb"]
                cap = _["play_10"].format(html.escape(str(details["title"])), details["duration_min"])
                internal_type = "youtube"
                log_label = "Apple Music"

            elif "playlist" in url:
                spotify = True
                try:
                    details, plist_id = await Apple.playlist(url)
                except Exception as e:
                    return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)
                if not details or not plist_id:
                    return await mystic.edit_text(_["play_3"])

                plist_type = "apple"
                img = config.PLAYLIST_IMG_URL
                cap = _["play_12"].format(app.mention, requester_mention)
                internal_type = "playlist"
                log_label = "Apple Music playlist"

            else:
                return await mystic.edit_text(_["play_3"])

        elif await Resso.valid(url):
            try:
                details, track_id = await Resso.track(url)
            except Exception as e:
                return await mystic.edit_text(f"{_['play_3']}\nʀᴇᴀsᴏɴ: {html.escape(str(e))}")
            if not details or not track_id:
                return await mystic.edit_text(_["play_3"])

            img = details["thumb"]
            cap = _["play_10"].format(html.escape(str(details["title"])), details["duration_min"])
            internal_type = "youtube"
            log_label = "Resso"

        elif await SoundCloud.valid(url):
            try:
                details, track_path = await SoundCloud.download(url)
            except Exception as e:
                return await mystic.edit_text(f"{_['play_3']}\nʀᴇᴀsᴏɴ: {html.escape(str(e))}")
            if not details or not track_path:
                return await mystic.edit_text(_["play_3"])

            if details["duration_sec"] > config.DURATION_LIMIT:
                return await mystic.edit_text(
                    _["play_6"].format(config.DURATION_LIMIT_MIN, app.mention),
                    parse_mode=ParseMode.HTML,
                )

            try:
                internal_type = "soundcloud"
                if not fplay:
                    req_id = await maybe_submit_dj_request(
                        vc_chat_id=chat_id,
                        original_chat_id=message.chat.id,
                        user_id=user_id,
                        user_name=user_name,
                        details=details,
                        streamtype=internal_type,
                    )
                    if req_id:
                        return await mystic.edit_text(
                            "🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ sᴜʙᴍɪᴛᴛᴇᴅ!</b>\n<i>ᴡᴀɪᴛɪɴɢ ғᴏʀ ᴀɴ ᴀᴅᴍɪɴ ᴛᴏ ✅ ᴀᴘᴘʀᴏᴠᴇ ɪɴ ᴄʜᴀᴛ.</i>",
                            parse_mode=ParseMode.HTML,
                        )
                await stream(
                    _,
                    mystic,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    message.chat.id,
                    streamtype=internal_type,
                    forceplay=bool(fplay),
                )
            except Exception as e:
                err = (
                    str(e)
                    if type(e).__name__ == "AssistantErr"
                    else _["general_2"].format(type(e).__name__)
                )
                return await mystic.edit_text(err, parse_mode=ParseMode.HTML)

            await play_logs(message, streamtype="Soundcloud")
            with contextlib.suppress(Exception):
                await mystic.delete()
            return

        else:
            if not await is_safe_http_url(url):
                return await mystic.edit_text("❌ Invalid or restricted stream URL.")

            await mystic.edit_text(_["str_2"])
            try:
                internal_type = "index"
                if not fplay:
                    req_id = await maybe_submit_dj_request(
                        vc_chat_id=chat_id,
                        original_chat_id=message.chat.id,
                        user_id=user_id,
                        user_name=user_name,
                        details=url,
                        streamtype=internal_type,
                        video=bool(video),
                    )
                    if req_id:
                        return await mystic.edit_text(
                            "🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ sᴜʙᴍɪᴛᴛᴇᴅ!</b>\n<i>ᴡᴀɪᴛɪɴɢ ғᴏʀ ᴀɴ ᴀᴅᴍɪɴ ᴛᴏ ✅ ᴀᴘᴘʀᴏᴠᴇ ɪɴ ᴄʜᴀᴛ.</i>",
                            parse_mode=ParseMode.HTML,
                        )
                await stream(
                    _,
                    mystic,
                    user_id,
                    url,
                    chat_id,
                    user_name,
                    message.chat.id,
                    video=bool(video),
                    streamtype=internal_type,
                    forceplay=bool(fplay),
                )
            except Exception as e:
                err = (
                    str(e)
                    if type(e).__name__ == "AssistantErr"
                    else _["general_2"].format(type(e).__name__)
                )
                return await mystic.edit_text(err, parse_mode=ParseMode.HTML)

            return await play_logs(message, streamtype="M3U8 or Index Link")

    else:
        if len(message.command) < 2:
            buttons = botplaylist_markup(_)
            return await mystic.edit_text(
                _["play_18"],
                reply_markup=InlineKeyboardMarkup(buttons),
                parse_mode=ParseMode.HTML,
            )

        slider = True
        raw_parts = (message.text or message.caption or "").split(None, 1)
        query = raw_parts[1] if len(raw_parts) > 1 else ""
        query = re.sub(r"(?:^|\s)-v(?:\s|$)", " ", query).strip()
        if not query:
            buttons = botplaylist_markup(_)
            return await mystic.edit_text(
                _["play_18"],
                reply_markup=InlineKeyboardMarkup(buttons),
                parse_mode=ParseMode.HTML,
            )

        try:
            details, track_id = await YouTube.track(query)
        except Exception as e:
            return await mystic.edit_text(_fmt_err_reason(_["play_3"], e), parse_mode=ParseMode.HTML)

        internal_type = "youtube"
        log_label = "Youtube Track"

    if str(playmode) == "Direct":
        if not plist_type:
            if details.get("duration_min"):
                duration_sec = time_to_seconds(details["duration_min"])
                if duration_sec and duration_sec > config.DURATION_LIMIT:
                    return await mystic.edit_text(
                        _["play_6"].format(config.DURATION_LIMIT_MIN, app.mention),
                        parse_mode=ParseMode.HTML,
                    )
            else:
                buttons = livestream_markup(
                    _,
                    track_id,
                    user_id,
                    "v" if video else "a",
                    "c" if channel else "g",
                    "f" if fplay else "d",
                )
                return await mystic.edit_text(
                    _["play_13"],
                    reply_markup=InlineKeyboardMarkup(buttons),
                )

        if not plist_type and not fplay:
            req_id = await maybe_submit_dj_request(
                vc_chat_id=chat_id,
                original_chat_id=message.chat.id,
                user_id=user_id,
                user_name=user_name,
                details=details,
                streamtype=internal_type,
                video=bool(video),
                spotify=bool(spotify),
            )
            if req_id:
                await mystic.edit_text(
                    "🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ sᴜʙᴍɪᴛᴛᴇᴅ!</b>\n<i>ᴡᴀɪᴛɪɴɢ ғᴏʀ ᴀɴ ᴀᴅᴍɪɴ ᴛᴏ ✅ ᴀᴘᴘʀᴏᴠᴇ ɪɴ ᴄʜᴀᴛ.</i>",
                    parse_mode=ParseMode.HTML,
                )
                return

        try:
            await stream(
                _,
                mystic,
                user_id,
                details,
                chat_id,
                user_name,
                message.chat.id,
                video=bool(video),
                streamtype=internal_type,
                spotify=spotify,
                forceplay=bool(fplay),
            )
        except Exception as e:
            err = (
                str(e)
                if type(e).__name__ == "AssistantErr"
                else _["general_2"].format(type(e).__name__)
            )
            with contextlib.suppress(Exception):
                await mystic.edit_text(err, parse_mode=ParseMode.HTML)
            return

        with contextlib.suppress(Exception):
            await mystic.delete()
        return await play_logs(message, streamtype=log_label)

    else:
        if plist_type:
            ran_hash = "".join(
                random.choices(string.ascii_uppercase + string.digits, k=10)
            )
            if len(lyrical) > 2048:
                for k in list(lyrical.keys())[:512]:
                    lyrical.pop(k, None)
            lyrical[ran_hash] = plist_id
            buttons = playlist_markup(
                _,
                ran_hash,
                user_id,
                plist_type,
                "c" if channel else "g",
                "f" if fplay else "d",
            )
            with contextlib.suppress(Exception):
                await mystic.delete()
            photo_target = img
            try:
                await message.reply_photo(
                    photo=photo_target,
                    caption=cap,
                    parse_mode=ParseMode.HTML,
                    reply_markup=InlineKeyboardMarkup(buttons),
                )
            except Exception:
                await message.reply_text(
                    text=cap,
                    parse_mode=ParseMode.HTML,
                    reply_markup=InlineKeyboardMarkup(buttons),
                )
            plist_label_map = {
                "yt": "Youtube playlist",
                "spplay": "Spotify playlist",
                "spalbum": "Spotify album",
                "spartist": "Spotify artist",
                "apple": "Apple Music playlist",
            }
            return await play_logs(
                message, streamtype=plist_label_map.get(plist_type, "Playlist")
            )

        else:
            if slider:
                buttons = slider_markup(
                    _,
                    track_id,
                    user_id,
                    query,
                    0,
                    "c" if channel else "g",
                    "f" if fplay else "d",
                )
                await mystic.delete()
                cap_txt = _["play_10"].format(
                    html.escape(details["title"].title()),
                    details["duration_min"],
                )
                log_stream = "Searched on YouTube"
            else:
                buttons = track_markup(
                    _,
                    track_id,
                    user_id,
                    "c" if channel else "g",
                    "f" if fplay else "d",
                )
                await mystic.delete()
                cap_txt = _["play_10"].format(
                    html.escape(str(details["title"])),
                    details["duration_min"],
                )
                log_stream = "URL Search Inline"

            try:
                await message.reply_photo(
                    photo=details["thumb"],
                    caption=cap_txt,
                    parse_mode=ParseMode.HTML,
                    reply_markup=InlineKeyboardMarkup(buttons),
                )
            except Exception:
                await message.reply_text(
                    text=cap_txt,
                    parse_mode=ParseMode.HTML,
                    reply_markup=InlineKeyboardMarkup(buttons),
                )
            return await play_logs(message, streamtype=log_stream)


@app.on_callback_query(filters.regex(r"^MusicStream\s") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def play_music(client, CallbackQuery, _):
    orig_chat_id = CallbackQuery.message.chat.id if CallbackQuery.message else 0
    try:
        if not CallbackQuery.from_user or not CallbackQuery.data or not orig_chat_id:
            return await CallbackQuery.answer()
        callback_data = CallbackQuery.data.split(None, 1)[1]
        vidid, user_id, mode, cplay, fplay = callback_data.split("|")

        if CallbackQuery.from_user.id != int(user_id):
            return await CallbackQuery.answer(_["playcb_1"], show_alert=True)

        chat_id, channel = await get_channeplayCB(_, cplay, CallbackQuery)
        if not chat_id:
            return

        user_name = CallbackQuery.from_user.first_name
        with contextlib.suppress(Exception):
            await CallbackQuery.message.delete()
        with contextlib.suppress(Exception):
            await CallbackQuery.answer()

        safe_chan = html.escape(str(channel)) if channel else ""
        load_text = _["play_2"].format(safe_chan) if safe_chan else random.choice(AYU)
        try:
            mystic = await app.send_message(orig_chat_id, load_text, parse_mode=ParseMode.HTML)
        except FloodWait as e:
            await asyncio.sleep(min(int(e.value), 10))
            mystic = await app.send_message(orig_chat_id, load_text, parse_mode=ParseMode.HTML)
        except RandomIdDuplicate:
            mystic = await app.send_message(orig_chat_id, load_text, parse_mode=ParseMode.HTML)

        vidid = lyrical.get(vidid, vidid)
        details, track_id = await YouTube.track(vidid, videoid=vidid)

        if details.get("duration_min"):
            duration_sec = time_to_seconds(details["duration_min"])
            if duration_sec and duration_sec > config.DURATION_LIMIT:
                return await mystic.edit_text(
                    _["play_6"].format(config.DURATION_LIMIT_MIN, app.mention),
                    parse_mode=ParseMode.HTML,
                )
        else:
            buttons = livestream_markup(
                _,
                track_id,
                CallbackQuery.from_user.id,
                mode,
                "c" if cplay == "c" else "g",
                "f" if fplay == "f" else "d",
            )
            return await mystic.edit_text(
                _["play_13"], reply_markup=InlineKeyboardMarkup(buttons)
            )

        video = mode == "v"
        forceplay = fplay == "f"

        if not forceplay:
            req_id = await maybe_submit_dj_request(
                vc_chat_id=chat_id,
                original_chat_id=orig_chat_id,
                user_id=CallbackQuery.from_user.id,
                user_name=user_name,
                details=details,
                streamtype="youtube",
                video=bool(video),
            )
            if req_id:
                return await mystic.edit_text(
                    "🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ sᴜʙᴍɪᴛᴛᴇᴅ!</b>\n<i>ᴡᴀɪᴛɪɴɢ ғᴏʀ ᴀɴ ᴀᴅᴍɪɴ ᴛᴏ ✅ ᴀᴘᴘʀᴏᴠᴇ ɪɴ ᴄʜᴀᴛ.</i>",
                    parse_mode=ParseMode.HTML,
                )

        await stream(
            _,
            mystic,
            CallbackQuery.from_user.id,
            details,
            chat_id,
            user_name,
            CallbackQuery.message.chat.id,
            bool(video),
            streamtype="youtube",
            forceplay=bool(forceplay),
        )

        await play_logs(
            CallbackQuery.message,
            streamtype="Youtube Inline Track",
            query=str(details.get("title") or vidid),
            actor=CallbackQuery.from_user,
        )
        with contextlib.suppress(Exception):
            await mystic.delete()

    except Exception as e:
        err = (
            redact_secrets(str(e))
            if type(e).__name__ == "AssistantErr"
            else _["general_2"].format(type(e).__name__)
        )
        if "mystic" in locals() and mystic is not None:
            with contextlib.suppress(Exception):
                return await mystic.edit_text(err, parse_mode=ParseMode.HTML)
        if orig_chat_id:
            with contextlib.suppress(Exception):
                return await app.send_message(orig_chat_id, err, parse_mode=ParseMode.HTML)


@app.on_callback_query(filters.regex(r"^AnonymousAdmin$") & ~BANNED_USERS)
@capture_callback_err
async def anonymous_check(client, CallbackQuery):
    try:
        await CallbackQuery.answer(
            "» ʀᴇᴠᴇʀᴛ ʙᴀᴄᴋ ᴛᴏ ᴜsᴇʀ ᴀᴄᴄᴏᴜɴᴛ :\n\n"
            "ᴏᴘᴇɴ ʏᴏᴜʀ ɢʀᴏᴜᴘ sᴇᴛᴛɪɴɢs.\n"
            "-> ᴀᴅᴍɪɴɪsᴛʀᴀᴛᴏʀs\n-> ᴄʟɪᴄᴋ ᴏɴ ʏᴏᴜʀ ɴᴀᴍᴇ\n"
            "-> ᴜɴᴄʜᴇᴄᴋ ᴀɴᴏɴʏᴍᴏᴜs ᴀᴅᴍɪɴ ᴘᴇʀᴍɪssɪᴏɴs.",
            show_alert=True,
        )
    except Exception:
        pass


@app.on_callback_query(filters.regex(r"^AnniePlaylists\s") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def play_playlists_command(client, CallbackQuery, _):
    orig_chat_id = CallbackQuery.message.chat.id if CallbackQuery.message else 0
    try:
        if not CallbackQuery.from_user or not CallbackQuery.data or not orig_chat_id:
            return await CallbackQuery.answer()
        callback_data = CallbackQuery.data.split(None, 1)[1]
        videoid, user_id, ptype, mode, cplay, fplay = callback_data.split("|")

        if CallbackQuery.from_user.id != int(user_id):
            return await CallbackQuery.answer(_["playcb_1"], show_alert=True)

        chat_id, channel = await get_channeplayCB(_, cplay, CallbackQuery)
        if not chat_id:
            return
        user_name = CallbackQuery.from_user.first_name
        with contextlib.suppress(Exception):
            await CallbackQuery.message.delete()
        with contextlib.suppress(Exception):
            await CallbackQuery.answer()

        safe_chan = html.escape(str(channel)) if channel else ""
        load_text = _["play_2"].format(safe_chan) if safe_chan else random.choice(AYU)
        try:
            mystic = await app.send_message(orig_chat_id, load_text, parse_mode=ParseMode.HTML)
        except FloodWait as e:
            await asyncio.sleep(min(int(e.value), 10))
            mystic = await app.send_message(orig_chat_id, load_text, parse_mode=ParseMode.HTML)
        except RandomIdDuplicate:
            mystic = await app.send_message(orig_chat_id, load_text, parse_mode=ParseMode.HTML)

        videoid = lyrical.get(videoid)
        if not videoid:
            return await mystic.edit_text(_["play_3"])
        video = mode == "v"
        forceplay = fplay == "f"
        spotify = True

        if ptype == "yt":
            spotify = False
            result = await YouTube.playlist(
                "",
                config.PLAYLIST_FETCH_LIMIT,
                CallbackQuery.from_user.id,
                videoid=videoid,
            )
            internal_type = "playlist"
            log_label = "Youtube playlist"
        elif ptype == "spplay":
            result, _pid = await Spotify.playlist(videoid)
            internal_type = "playlist"
            log_label = "Spotify playlist"
        elif ptype == "spalbum":
            result, _pid = await Spotify.album(videoid)
            internal_type = "playlist"
            log_label = "Spotify album"
        elif ptype == "spartist":
            result, _pid = await Spotify.artist(videoid)
            internal_type = "playlist"
            log_label = "Spotify artist"
        elif ptype == "apple":
            result, _pid = await Apple.playlist(videoid, True)
            internal_type = "playlist"
            log_label = "Apple Music playlist"
        else:
            return await mystic.edit_text(_["play_3"])
        if not result:
            return await mystic.edit_text(_["play_3"])

        await stream(
            _,
            mystic,
            CallbackQuery.from_user.id,
            result,
            chat_id,
            user_name,
            CallbackQuery.message.chat.id,
            bool(video),
            streamtype=internal_type,
            spotify=spotify,
            forceplay=bool(forceplay),
        )

        await play_logs(
            CallbackQuery.message,
            streamtype=log_label,
            query=str(videoid or "Playlist"),
            actor=CallbackQuery.from_user,
        )
        with contextlib.suppress(Exception):
            await mystic.delete()

    except Exception as e:
        err = (
            redact_secrets(str(e))
            if type(e).__name__ == "AssistantErr"
            else _["general_2"].format(type(e).__name__)
        )
        if "mystic" in locals() and mystic is not None:
            with contextlib.suppress(Exception):
                return await mystic.edit_text(err, parse_mode=ParseMode.HTML)
        if orig_chat_id:
            with contextlib.suppress(Exception):
                return await app.send_message(orig_chat_id, err, parse_mode=ParseMode.HTML)


@app.on_callback_query(filters.regex(r"^slider\s") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def slider_queries(client, CallbackQuery, _):
    try:
        if not CallbackQuery.from_user or not CallbackQuery.data:
            return await CallbackQuery.answer()
        callback_data = CallbackQuery.data.split(None, 1)[1]
        what, rtype, query_tok, user_id, cplay, fplay = callback_data.split("|")
        real_query = lyrical.get(query_tok, query_tok)

        if CallbackQuery.from_user.id != int(user_id):
            return await CallbackQuery.answer(_["playcb_1"], show_alert=True)

        rtype = int(rtype)
        query_type = (rtype + 1) if what == "F" else (rtype - 1)

        if query_type > 9:
            query_type = 0
        if query_type < 0:
            query_type = 9

        title, duration_min, thumbnail, vidid = await YouTube.slider(
            real_query, query_type
        )

        buttons = slider_markup(_, vidid, user_id, query_tok, query_type, cplay, fplay)
        med = InputMediaPhoto(
            media=thumbnail,
            caption=_["play_10"].format(
                html.escape(title.title()),
                duration_min,
            ),
            parse_mode=ParseMode.HTML,
        )

        await CallbackQuery.edit_message_media(
            media=med, reply_markup=InlineKeyboardMarkup(buttons)
        )
        await CallbackQuery.answer(_["playcb_2"])

    except Exception:
        try:
            await CallbackQuery.answer(_["play_14"], show_alert=False)
        except Exception:
            pass
