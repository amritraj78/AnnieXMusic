# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import random
import time
from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.errors import MessageIdInvalid
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions
from config import (
    BANNED_USERS,
    BOT_USERNAME,
    SOUNCLOUD_IMG_URL,
    STREAM_IMG_URL,
    SUPPORT_CHAT,
    TELEGRAM_AUDIO_URL,
    TELEGRAM_VIDEO_URL,
    confirmer,
    lyrical,
)
from strings import get_string
from AnnieXMedia import YouTube, app
from AnnieXMedia.platforms.Telegram import tg_download_tasks
from AnnieXMedia.core.call import (
    AUDIO_FX_FILTERS,
    StreamController,
    get_audio_settings,
    get_track_elapsed_seconds,
    resolve_track_source,
)
from AnnieXMedia.core.party_sync import register_and_clean_previous_card
from AnnieXMedia.core.prefetch import (
    queue_smart_autoplay_track,
    record_played_track,
    schedule_prefetch_next,
)
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.core.vc_state import schedule_snapshot_save
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import (
    autoplay_off,
    autoplay_on,
    get_active_chats,
    get_assistant,
    get_cmode,
    get_lang,
    get_upvote_count,
    is_active_chat,
    is_autoplay,
    is_music_playing,
    music_off,
    music_on,
    set_loop,
)
from AnnieXMedia.utils.decorators import ActualAdminCB
from AnnieXMedia.utils.errors import capture_callback_err
from AnnieXMedia.utils.formatters import seconds_to_min
from AnnieXMedia.utils.inline import close_markup, stream_markup, stream_markup_timer
from AnnieXMedia.utils.stream.autoclear import auto_clean
from AnnieXMedia.utils.thumbnails import get_thumb


checker = {}
voter: dict[int, dict[int, set[int]]] = {}


def parse_chat_info(chat_info: str):
    if "_" in chat_info:
        parts = chat_info.split("_")
        return int(parts[0]), parts[1]
    return int(chat_info), None


@app.on_callback_query(filters.regex(r"^unban_assistant$") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def unban_assistant(_, callback: CallbackQuery, _lang):
    if not callback.message or not callback.message.chat:
        return
    chat_id = callback.message.chat.id
    userbot = await get_assistant(chat_id)
    if not userbot or not getattr(userbot, "id", None):
        return await callback.answer("Assistant unavailable.", show_alert=True)
    try:
        await app.unban_chat_member(chat_id, userbot.id)
        await callback.answer(
            "ᴍʏ ᴀssɪsᴛᴀɴᴛ ɪᴅ ᴜɴʙᴀɴɴᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ🥰🥳\n\n➻ ɴᴏᴡ ʏᴏᴜ ᴄᴀɴ ᴘʟᴀʏ sᴏɴɢs🫠🔉\n\nTʜᴀɴᴋ ʏᴏᴜ💗",
            show_alert=True,
        )
    except Exception:
        await callback.answer(
            "Fᴀɪʟᴇᴅ ᴛᴏ ᴜɴʙᴀɴ ᴍʏ ᴀssɪsᴛᴀɴᴛ ʙᴇᴄᴀᴜsᴇ ɪ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ʙᴀɴ ᴘᴏᴡᴇʀ\n\n➻ Pʟᴇᴀsᴇ ᴘʀᴏᴠɪᴅᴇ ᴍᴇ ʙᴀɴ ᴘᴏᴡᴇʀ sᴏ ᴛʜᴀᴛ ɪ ᴄᴀɴ ᴜɴʙᴀɴ ᴍʏ ᴀssɪsᴛᴀɴᴛ ɪᴅ",
            show_alert=True,
        )


async def _execute_admin_action(
    callback: CallbackQuery,
    _,
    chat_id: int,
    command: str,
    user_mention: str,
    *,
    delete_panel: bool = True,
):
    if command == "Pause":
        if not await is_music_playing(chat_id):
            return await callback.answer(_["admin_1"], show_alert=True)
        await callback.answer()
        await StreamController.pause_stream(chat_id)
        await music_off(chat_id)
        await callback.message.reply_text(_["admin_2"].format(user_mention), parse_mode=ParseMode.HTML, reply_markup=close_markup(_))

    elif command == "Resume":
        if await is_music_playing(chat_id):
            return await callback.answer(_["admin_3"], show_alert=True)
        await callback.answer()
        await StreamController.resume_stream(chat_id)
        await music_on(chat_id)
        await callback.message.reply_text(_["admin_4"].format(user_mention), parse_mode=ParseMode.HTML, reply_markup=close_markup(_))

    elif command in ["Stop", "End"]:
        await callback.answer()
        await StreamController.stop_stream(chat_id)
        await set_loop(chat_id, 0)
        await callback.message.reply_text(
            _["admin_5"].format(user_mention),
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )
        if delete_panel and callback.message:
            try:
                await callback.message.delete()
            except Exception:
                pass

    elif command == "Loop":
        await callback.answer()
        await set_loop(chat_id, 3)
        await callback.message.reply_text(
            _["admin_41"].format(user_mention, 3),
            parse_mode=ParseMode.HTML,
        )

    elif command == "Shuffle":
        async with StreamController._lock_for(chat_id):
            playlist = db.get(chat_id)
            if not playlist:
                return await callback.answer(_["admin_42"], show_alert=True)
            try:
                popped = playlist.pop(0)
            except Exception:
                return await callback.answer(_["admin_43"], show_alert=True)
            if not playlist:
                playlist.insert(0, popped)
                return await callback.answer(_["admin_43"], show_alert=True)
            random.shuffle(playlist)
            playlist.insert(0, popped)
        await callback.answer()
        schedule_snapshot_save(chat_id, force=True)
        schedule_prefetch_next(chat_id)
        await callback.message.reply_text(
            _["admin_44"].format(user_mention),
            parse_mode=ParseMode.HTML,
        )

    elif command == "Autoplay":
        cur_ap = await is_autoplay(chat_id)
        if cur_ap:
            await autoplay_off(chat_id)
            await callback.answer("📻 Smart Autoplay Radio: OFF", show_alert=True)
        else:
            await autoplay_on(chat_id)
            await callback.answer("📻 Smart Autoplay Radio: ON", show_alert=True)

    elif command == "FXCycle":
        fx_keys = tuple(AUDIO_FX_FILTERS.keys())
        cur_fx = str(get_audio_settings(chat_id).get("fx") or "normal")
        next_idx = (fx_keys.index(cur_fx) + 1) % len(fx_keys) if cur_fx in fx_keys else 0
        next_fx = fx_keys[next_idx]
        await StreamController.apply_audio_settings(chat_id, fx=next_fx)
        await callback.answer(f"🎛️ Audio FX: {next_fx.upper()}", show_alert=True)

    elif command in ["Skip", "Replay"]:
        await handle_skip_replay(callback, _, chat_id, command, user_mention)

    else:
        await handle_seek(callback, _, chat_id, command, user_mention)


async def _is_authorized_chat(callback: CallbackQuery, chat_id: int) -> bool:
    msg_chat_id = callback.message.chat.id if callback.message and callback.message.chat else 0
    allowed_chats = {msg_chat_id}
    cmode_chat = await get_cmode(msg_chat_id)
    if cmode_chat:
        allowed_chats.add(cmode_chat)
    return chat_id in allowed_chats


@app.on_callback_query(filters.regex(r"^stream_admin\s") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def manage_callback(client, callback: CallbackQuery, _):
    parts = (callback.data or "").strip().split(None, 1)
    if len(parts) < 2 or "|" not in parts[1]:
        return
    command, chat_info = parts[1].split("|", 1)
    try:
        chat_id, _counter = parse_chat_info(chat_info)
    except ValueError:
        return
    if not await _is_authorized_chat(callback, chat_id):
        return await callback.answer("Unauthorized chat control.", show_alert=True)
    if not await is_active_chat(chat_id):
        return await callback.answer(_["general_5"], show_alert=True)
    user_mention = callback.from_user.mention if callback.from_user else "Admin"
    await _execute_admin_action(callback, _, chat_id, command, user_mention)


@app.on_callback_query(filters.regex(r"^(?:ADMIN\s+)?UpVote\|") & ~BANNED_USERS)
@capture_callback_err
async def upvote_callback(client, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer("Action not allowed.", show_alert=True)
    try:
        lang = await get_lang(callback.message.chat.id)
        _ = get_string(lang)
    except Exception:
        _ = get_string("en")

    payload = (callback.data or "").split("|", 1)[1] if "|" in (callback.data or "") else ""
    if "_" not in payload:
        return await callback.answer("Invalid vote payload.", show_alert=True)
    raw_cid, mode = payload.rsplit("_", 1)
    try:
        chat_id = int(raw_cid)
    except ValueError:
        return await callback.answer("Invalid chat target.", show_alert=True)

    if not await _is_authorized_chat(callback, chat_id):
        return await callback.answer("Unauthorized chat control.", show_alert=True)
    if not await is_active_chat(chat_id):
        return await callback.answer(_["general_5"], show_alert=True)

    msg_id = callback.message.id
    playing = db.get(chat_id)
    track_ref = (confirmer.get(chat_id) or {}).get(msg_id)
    if not track_ref or not playing:
        return await callback.answer("This vote prompt has expired.", show_alert=True)
    if track_ref.get("vidid") != playing[0].get("vidid") or track_ref.get("file") != playing[0].get("file"):
        return await callback.answer("This vote prompt has expired.", show_alert=True)

    needed = max(1, int(await get_upvote_count(callback.message.chat.id)))
    chat_voters = voter.setdefault(chat_id, {})
    if len(chat_voters) > 256:
        chat_voters.clear()
    voters = chat_voters.setdefault(msg_id, set())
    uid = callback.from_user.id
    if uid in voters:
        voters.remove(uid)
        await callback.answer(f"Vote removed ({len(voters)}/{needed}).")
    else:
        voters.add(uid)
        if len(voters) < needed:
            await callback.answer(f"Voted ({len(voters)}/{needed}).")

    if len(voters) < needed:
        try:
            await callback.edit_message_reply_markup(
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton(text=f"ᴠᴏᴛᴇ ({len(voters)}/{needed})", callback_data=callback.data)]]
                )
            )
        except Exception:
            pass
        return

    chat_voters.pop(msg_id, None)
    if chat_id in confirmer:
        confirmer[chat_id].pop(msg_id, None)
    await _execute_admin_action(
        callback,
        _,
        chat_id,
        mode,
        callback.from_user.mention,
        delete_panel=True,
    )
    with contextlib.suppress(Exception):
        await callback.message.delete()


@app.on_callback_query(filters.regex(r"^(?:track_vibe|track_top)\|") & ~BANNED_USERS)
@capture_callback_err
async def vibe_and_charts_callback(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message:
        return await callback.answer()
    action, raw_cid = (callback.data or "").split("|", 1)
    try:
        chat_id = int(raw_cid)
    except ValueError:
        return await callback.answer("ɪɴᴠᴀʟɪᴅ ᴄʜᴀᴛ.", show_alert=True)

    if not await _is_authorized_chat(callback, chat_id):
        return await callback.answer("ᴜɴᴀᴜᴛʜᴏʀɪᴢᴇᴅ ᴄʜᴀᴛ.", show_alert=True)

    from AnnieXMedia.core.charts import get_group_top_tracks, toggle_track_vibe

    if action == "track_vibe":
        playing = db.get(chat_id)
        if not playing or not await is_active_chat(chat_id):
            return await callback.answer("🎵 ɴᴏ sᴏɴɢ ɪs ᴄᴜʀʀᴇɴᴛʟʏ ᴘʟᴀʏɪɴɢ.", show_alert=True)
        res = await toggle_track_vibe(chat_id, playing[0], callback.from_user.id)
        if res.get("liked"):
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.party_sync import schedule_quest_action

                schedule_quest_action(
                    callback.from_user.id,
                    "vibe",
                    callback.from_user.first_name or "Listener",
                )
        lbl = "❤️ ᴠɪʙᴇᴅ!" if res["liked"] else "🤍 ᴠɪʙᴇ ʀᴇᴍᴏᴠᴇᴅ"
        return await callback.answer(
            f"{lbl} ({res['likes']} ᴠɪʙᴇs · {res['plays']} ᴘʟᴀʏs)",
            show_alert=False,
        )

    top = await get_group_top_tracks(chat_id, limit=5)
    if not top:
        return await callback.answer("📊 ᴘʟᴀʏ sᴏᴍᴇ sᴏɴɢs ғɪʀsᴛ ᴛᴏ ʙᴜɪʟᴅ ɢʀᴏᴜᴘ ᴄʜᴀʀᴛs!", show_alert=True)
    lines = ["📊 <b>ɢʀᴏᴜᴘ ᴛᴏᴘ 5 ʜɪᴛs</b>\n"]
    for i, doc in enumerate(top, 1):
        t = html.escape(str(doc.get("title") or "ᴛʀᴀᴄᴋ")[:46])
        p = int(doc.get("plays") or 0)
        lk = int(doc.get("likes") or 0)
        lines.append(f"<b>{i}.</b> {t}\n   └ <code>{p} ᴘʟᴀʏs · ❤️ {lk}</code>")
    lines.append("\n<i>ʀᴜɴ /toptracks ᴏʀ /wrapped ғᴏʀ ғᴜʟʟ ᴄʜᴀʀᴛs &amp; 1-ᴛᴀᴘ ᴘʟᴀʏ!</i>")
    await callback.answer("📊 ɢʀᴏᴜᴘ ᴛᴏᴘ 5 ʟᴏᴀᴅᴇᴅ")
    with contextlib.suppress(Exception):
        await callback.message.reply_text(
            "\n".join(lines),
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(get_string("en")),
        )


@app.on_callback_query(filters.regex(r"^track_react\|") & ~BANNED_USERS)
@capture_callback_err
async def track_reaction_callback(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    try:
        chat_id = int(parts[1])
    except ValueError:
        return await callback.answer()
    kind = parts[2].strip().lower()

    if not await _is_authorized_chat(callback, chat_id):
        return await callback.answer("ᴜɴᴀᴜᴛʜᴏʀɪᴢᴇᴅ ᴄʜᴀᴛ.", show_alert=True)
    playing = db.get(chat_id)
    if not playing or not isinstance(playing[0], dict) or not await is_active_chat(chat_id):
        return await callback.answer("🎵 ɴᴏ sᴏɴɢ ɪs ᴄᴜʀʀᴇɴᴛʟʏ ᴘʟᴀʏɪɴɢ.", show_alert=True)

    from AnnieXMedia.core.reactions import REACTION_SPECS, toggle_reaction

    res = toggle_reaction(chat_id, playing[0], callback.from_user.id, kind)
    if not res.get("ok"):
        return await callback.answer()
    emoji_map = {k: (e, lbl) for k, e, lbl in REACTION_SPECS}
    em, lbl = emoji_map.get(kind, ("🔥", "Reacted"))
    if res.get("active"):
        with contextlib.suppress(Exception):
            from AnnieXMedia.core.party_sync import schedule_quest_action

            schedule_quest_action(
                callback.from_user.id,
                "vibe",
                callback.from_user.first_name or "Listener",
            )
        await callback.answer(f"{em} {lbl}")
    else:
        await callback.answer("Reaction removed")

    with contextlib.suppress(Exception):
        orig_cid = int(playing[0].get("chat_id") or callback.message.chat.id)
        _lang = get_string(await get_lang(orig_cid))
        old_rm = getattr(callback.message, "reply_markup", None)
        has_timer = bool(
            old_rm
            and getattr(old_rm, "inline_keyboard", None)
            and old_rm.inline_keyboard
            and old_rm.inline_keyboard[0]
            and old_rm.inline_keyboard[0][0].callback_data == "GetTimer"
        )
        if has_timer:
            from AnnieXMedia.utils.inline.play import generate_progress_bar
            from AnnieXMedia.utils.formatters import time_to_seconds

            played_str = seconds_to_min(get_track_elapsed_seconds(playing[0], is_playing=True))
            dur_str = playing[0].get("dur") or "0:00"
            bar = generate_progress_bar(time_to_seconds(played_str), time_to_seconds(dur_str))
            new_kb = (
                [[InlineKeyboardButton(text=f"{played_str} {bar} {dur_str}", callback_data="GetTimer")]]
                + stream_markup(_lang, chat_id)
            )
        else:
            new_kb = stream_markup(_lang, chat_id)
        await callback.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(new_kb))


async def _update_stream_card(callback: CallbackQuery, text_msg: str, reply_markup=None):
    try:
        if callback.message and (callback.message.photo or callback.message.video):
            await callback.edit_message_caption(caption=text_msg, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
        else:
            await callback.edit_message_text(text_msg, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
    except Exception:
        try:
            await callback.message.reply_text(text_msg, parse_mode=ParseMode.HTML, reply_markup=reply_markup)
        except Exception:
            pass


async def _reply_photo_safe(target_msg, photo, caption: str, reply_markup: InlineKeyboardMarkup):
    """Send photo reply with text fallback if Telegram rejects photo media."""
    try:
        return await target_msg.reply_photo(
            photo=photo, caption=caption, parse_mode=ParseMode.HTML, reply_markup=reply_markup
        )
    except Exception:
        return await target_msg.reply_text(caption, parse_mode=ParseMode.HTML, reply_markup=reply_markup)


async def handle_skip_replay(callback: CallbackQuery, _, chat_id: int, command: str, user_mention: str):
    if command == "Skip":
        await set_loop(chat_id, 0)
        text_msg = f"➻ sᴛʀᴇᴀᴍ sᴋɪᴩᴩᴇᴅ 🎄\n│ \n└ʙʏ : {user_mention} 🥀"
        popped = None
        has_next = False
        async with StreamController._lock_for(chat_id):
            StreamController._mark_transition(chat_id)
            playlist = db.get(chat_id)
            if not playlist:
                return await callback.answer(_["queue_2"], show_alert=True)
            popped = playlist.pop(0)
            has_next = bool(playlist)
        if popped:
            await auto_clean(popped)
        playlist = db.get(chat_id)
        if (not has_next or not playlist) and popped and await is_autoplay(chat_id):
            await queue_smart_autoplay_track(chat_id, popped)
            playlist = db.get(chat_id)
        if not playlist:
            with contextlib.suppress(Exception):
                await callback.answer()
            await _update_stream_card(callback, text_msg)
            with contextlib.suppress(Exception):
                safe_chat = html.escape(callback.message.chat.title or "Chat")
                await callback.message.reply_text(
                    _["admin_6"].format(user_mention, safe_chat),
                    parse_mode=ParseMode.HTML,
                    reply_markup=close_markup(_),
                )
            with contextlib.suppress(Exception):
                await StreamController.stop_stream(chat_id)
            return
    else:
        text_msg = f"➻ sᴛʀᴇᴀᴍ ʀᴇᴩʟᴀʏᴇᴅ 🔁\n│ \n└ʙʏ : {user_mention} 🥀"
        playlist = db.get(chat_id)
        if not playlist:
            return await callback.answer(_["queue_2"], show_alert=True)
        StreamController._mark_transition(chat_id)

    with contextlib.suppress(Exception):
        await callback.answer()

    current_track = playlist[0]
    queued = str(current_track.get("file") or "")
    title = str(current_track.get("title") or "Unknown").title()
    safe_title = html.escape(title)
    safe_short_title = html.escape(title[:23])
    bot_user = getattr(app, "username", None) or BOT_USERNAME
    user = current_track["by"]
    duration = current_track["dur"]
    streamtype = current_track["streamtype"]
    videoid = current_track["vidid"]
    status = True if str(streamtype) == "video" else None

    if current_track.get("old_dur") and db.get(chat_id):
        db[chat_id][0]["dur"] = current_track["old_dur"]
        db[chat_id][0]["seconds"] = current_track["old_second"]
        db[chat_id][0]["speed_path"] = None
        db[chat_id][0]["speed"] = 1.0

    mystic = None
    if "vid_" in queued:
        mystic = await callback.message.reply_text(_["call_7"], link_preview_options=LinkPreviewOptions(is_disabled=True))

    src, direct, _is_live = await resolve_track_source(
        current_track, is_video=bool(status), mystic=mystic, prefer_download=True
    )
    if not src:
        err_msg = _["admin_7"].format(safe_title) if "live_" in queued else _["call_6"]
        if mystic:
            with contextlib.suppress(Exception):
                await mystic.edit_text(err_msg, parse_mode=ParseMode.HTML)
        else:
            await callback.message.reply_text(err_msg, parse_mode=ParseMode.HTML, reply_markup=close_markup(_))
        return

    image = None
    if "index_" not in queued and videoid not in ("telegram", "soundcloud"):
        with contextlib.suppress(Exception):
            image = await YouTube.thumbnail(videoid, True)

    try:
        await StreamController.skip_stream(chat_id, src, video=status, image=image)
    except Exception:
        if mystic:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_["call_6"])
        else:
            await callback.message.reply_text(_["call_6"])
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

    await _update_stream_card(callback, text_msg, close_markup(_))
    if mystic:
        with contextlib.suppress(Exception):
            await mystic.delete()

    buttons = stream_markup(_, chat_id)
    if "index_" in queued:
        run = await _reply_photo_safe(
            callback.message,
            photo=STREAM_IMG_URL,
            caption=_["stream_2"].format(user),
            reply_markup=InlineKeyboardMarkup(buttons),
        )
        card_kind = "tg"
    elif videoid == "telegram":
        run = await _reply_photo_safe(
            callback.message,
            photo=(TELEGRAM_AUDIO_URL if str(streamtype) == "audio" else TELEGRAM_VIDEO_URL),
            caption=_["stream_1"].format(SUPPORT_CHAT, safe_short_title, duration, user),
            reply_markup=InlineKeyboardMarkup(buttons),
        )
        card_kind = "tg"
    elif videoid == "soundcloud":
        run = await _reply_photo_safe(
            callback.message,
            photo=(SOUNCLOUD_IMG_URL if str(streamtype) == "audio" else TELEGRAM_VIDEO_URL),
            caption=_["stream_1"].format(SUPPORT_CHAT, safe_short_title, duration, user),
            reply_markup=InlineKeyboardMarkup(buttons),
        )
        card_kind = "tg"
    else:
        img = await get_thumb(
            videoid,
            meta={"title": title, "duration": duration, "thumb": db[chat_id][0].get("thumb")},
        )
        run = await _reply_photo_safe(
            callback.message,
            photo=img,
            caption=_["stream_1"].format(f"https://t.me/{bot_user}?start=info_{videoid}", safe_short_title, duration, user),
            reply_markup=InlineKeyboardMarkup(buttons),
        )
        card_kind = "tg" if "live_" in queued else "stream"

    if db.get(chat_id):
        db[chat_id][0]["mystic"] = run
        db[chat_id][0]["markup"] = card_kind
    if run and callback.message and callback.message.chat:
        spawn_task(
            register_and_clean_previous_card(callback.message.chat.id, run),
            name=f"clean_np_cb_{callback.message.chat.id}",
        )

    schedule_prefetch_next(chat_id)


async def handle_seek(callback: CallbackQuery, _, chat_id: int, command: str, user_mention: str):
    if command not in ("1", "2", "3", "4"):
        return await callback.answer("Invalid seek command.", show_alert=True)
    playing = db.get(chat_id)
    if not playing or len(playing) == 0:
        return await callback.answer(_["queue_2"], show_alert=True)
    try:
        duration_seconds = int(playing[0].get("seconds") or 0)
    except (TypeError, ValueError):
        duration_seconds = 0
    if duration_seconds == 0:
        return await callback.answer(_["admin_22"], show_alert=True)
    file_path = str(playing[0].get("file") or "")
    if "index_" in file_path or "live_" in file_path:
        return await callback.answer(_["admin_22"], show_alert=True)
    duration_played = get_track_elapsed_seconds(playing[0], is_playing=await is_music_playing(chat_id))
    duration_to_skip = 10 if int(command) in [1, 2] else 30
    duration = playing[0]["dur"]
    if int(command) in [1, 3]:
        if (duration_played - duration_to_skip) <= 10:
            bet = seconds_to_min(duration_played)
            return await callback.answer(
                f"» ʙᴏᴛ ɪs ᴜɴᴀʙʟᴇ ᴛᴏ sᴇᴇᴋ ʙᴇᴄᴀᴜsᴇ ᴛʜᴇ ᴅᴜʀᴀᴛɪᴏɴ ᴇxᴄᴇᴇᴅs.\n\n"
                f"ᴄᴜʀʀᴇɴᴛʟʏ ᴩʟᴀʏᴇᴅ : {bet} ᴍɪɴᴜᴛᴇs ᴏᴜᴛ ᴏғ {duration} ᴍɪɴᴜᴛᴇs.",
                show_alert=True
            )
        to_seek = max(1, duration_played - duration_to_skip + 1)
    else:
        if (duration_seconds - (duration_played + duration_to_skip)) <= 10:
            bet = seconds_to_min(duration_played)
            return await callback.answer(
                f"» ʙᴏᴛ ɪs ᴜɴᴀʙʟᴇ ᴛᴏ sᴇᴇᴋ ʙᴇᴄᴀᴜsᴇ ᴛʜᴇ ᴅᴜʀᴀᴛɪᴏɴ ᴇxᴄᴇᴇᴅs.\n\n"
                f"ᴄᴜʀʀᴇɴᴛʟʏ ᴩʟᴀʏᴇᴅ : {bet} ᴍɪɴᴜᴛᴇs ᴏᴜᴛ ᴏғ {duration} ᴍɪɴᴜᴛᴇs.",
                show_alert=True
            )
        to_seek = duration_played + duration_to_skip + 1
    await callback.answer()
    mystic = await callback.message.reply_text(_["admin_24"])
    speed_p = playing[0].get("speed_path")
    if speed_p:
        file_path = str(speed_p)
    elif "vid_" in file_path:
        is_vid = str(playing[0].get("streamtype") or "") == "video"
        file_path, direct, _is_live = await resolve_track_source(
            playing[0], is_video=is_vid, prefer_download=True
        )
        if not file_path:
            return await mystic.edit_text(_["admin_22"], reply_markup=close_markup(_))
        if direct and db.get(chat_id):
            db[chat_id][0]["file"] = file_path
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
    if not await is_music_playing(chat_id):
        await music_on(chat_id)
    if db.get(chat_id) and isinstance(db[chat_id][0], dict):
        if int(command) in [1, 3]:
            db[chat_id][0]["played"] = max(0, duration_played - duration_to_skip)
        else:
            db[chat_id][0]["played"] = min(duration_seconds, duration_played + duration_to_skip)
        db[chat_id][0]["played_started_at"] = time.time()
    seek_message = _["admin_25"].format(seconds_to_min(to_seek), user_mention)
    with contextlib.suppress(Exception):
        await mystic.edit_text(seek_message, parse_mode=ParseMode.HTML, reply_markup=close_markup(_))


_markup_task: asyncio.Task | None = None
_MARKUP_SEM = asyncio.Semaphore(5)


async def _refresh_chat_markup(chat_id: int) -> None:
    async with _MARKUP_SEM:
        try:
            if not await is_music_playing(chat_id):
                return
            playing = db.get(chat_id)
            if not playing or not isinstance(playing, list) or not isinstance(playing[0], dict):
                return
            duration_seconds = int(playing[0].get("seconds") or 0)
            if duration_seconds == 0:
                return
            mystic = playing[0].get("mystic")
            if not mystic:
                return
            if chat_id in checker and mystic.id in checker[chat_id]:
                if checker[chat_id][mystic.id] is False:
                    return
            try:
                orig_cid = int(playing[0].get("chat_id") or chat_id)
                language = await get_lang(orig_cid)
                _lang = get_string(language)
            except Exception:
                _lang = get_string("en")
            try:
                elapsed_sec = get_track_elapsed_seconds(playing[0], is_playing=True)
                buttons = stream_markup_timer(
                    _lang,
                    chat_id,
                    seconds_to_min(elapsed_sec),
                    playing[0].get("dur") or "0:00",
                )
                if buttons:
                    await mystic.edit_reply_markup(reply_markup=InlineKeyboardMarkup(buttons))
            except MessageIdInvalid:
                playing[0]["mystic"] = None
            except Exception:
                return
        except Exception:
            return


async def markup_timer():
    while True:
        try:
            await asyncio.sleep(6)
            active_chats = await get_active_chats()
        except asyncio.CancelledError:
            raise
        except Exception:
            await asyncio.sleep(4)
            continue
        if active_chats:
            await asyncio.gather(
                *(_refresh_chat_markup(cid) for cid in active_chats),
                return_exceptions=True,
            )


def ensure_markup_timer_running() -> bool:
    """Start or restart the live button markup updater if stopped."""
    global _markup_task
    if _markup_task is not None and not _markup_task.done():
        return False
    try:
        _markup_task = asyncio.get_running_loop().create_task(markup_timer(), name="markup_timer")
        return True
    except RuntimeError:
        return False


ensure_markup_timer_running()


@app.on_callback_query(filters.regex(r"^(?:close|close_data)$") & ~BANNED_USERS)
@capture_callback_err
async def close_menu(_, query: CallbackQuery):
    try:
        await query.answer()
        if not query.message:
            return
        chat = query.message.chat
        await query.message.delete()
        if chat.type != ChatType.PRIVATE:
            user_mention = query.from_user.mention if query.from_user else "Admin"
            msg = await app.send_message(
                chat.id,
                f"✅ ᴄʟᴏꜱᴇᴅ ʙʏ : {user_mention}",
                parse_mode=ParseMode.HTML,
            )
            await asyncio.sleep(2)
            await msg.delete()
    except Exception:
        pass


@app.on_callback_query(filters.regex(r"^stop_downloading$") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def stop_download(_, query: CallbackQuery, _lang):
    if not query.message:
        return await query.answer()
    task = tg_download_tasks.get(query.message.id) or lyrical.get(query.message.id)
    if not task:
        return await query.answer(_lang["tg_4"], show_alert=True)
    if task.done() or task.cancelled():
        return await query.answer(_lang["tg_5"], show_alert=True)
    try:
        task.cancel()
        tg_download_tasks.pop(query.message.id, None)
        lyrical.pop(query.message.id, None)
        await query.answer(_lang["tg_6"], show_alert=True)
        user_mention = query.from_user.mention if query.from_user else "Admin"
        return await query.edit_message_text(
            _lang["tg_7"].format(user_mention), parse_mode=ParseMode.HTML
        )
    except Exception:
        return await query.answer(_lang["tg_8"], show_alert=True)
