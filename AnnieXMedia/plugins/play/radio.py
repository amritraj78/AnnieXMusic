# Authored By Certified Coders © 2025
"""One-Tap Curated Vibe Radio Stations (/radio [mood]) backed by Smart Autoplay."""
import asyncio
import contextlib
import html
import random

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import (
    autoplay_on,
    get_cmode,
    get_lang,
    get_playtype,
    is_active_chat,
    is_maintenance,
)
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.stream.stream import stream
import config
from config import BANNED_USERS
from strings import get_string

_STATIONS = {
    "lofi": {
        "label": "🎧 ʟᴏ-ғɪ ᴄʜɪʟʟ",
        "queries": ["Hindi Lofi Chill Remix", "Arijit Singh Slowed Lofi"],
    },
    "retro": {
        "label": "🎬 ʙᴏʟʟʏᴡᴏᴏᴅ ʀᴇᴛʀᴏ",
        "queries": ["90s Bollywood Evergreen Romantic Hits", "Kumar Sanu Alka Yagnik Classics"],
    },
    "phonk": {
        "label": "🏋️ ɢʏᴍ ᴘʜᴏɴᴋ",
        "queries": ["Brazilian Phonk Workout Mix", "Aggressive Drift Phonk Hits"],
    },
    "sad": {
        "label": "💔 ʟᴀᴛᴇ ɴɪɢʜᴛ sᴀᴅ",
        "queries": ["Heartbreak Hindi Acoustic Songs", "Soulful Sad Bollywood Ballads"],
    },
    "party": {
        "label": "🔥 ᴘᴀʀᴛʏ ʜɪᴛs",
        "queries": ["Bollywood Dance Party Anthems", "Club Mix Hindi Punjabi Songs"],
    },
    "punjabi": {
        "label": "🥃 ᴘᴜɴᴊᴀʙɪ ʙᴀss",
        "queries": ["Latest Punjabi Bass Boosted Hits", "Diljit AP Dhillon Karan Aujla Hits"],
    },
}


def _radio_markup(_) -> InlineKeyboardMarkup:
    keys = list(_STATIONS.keys())
    rows = []
    for i in range(0, len(keys), 2):
        row = [
            InlineKeyboardButton(text=_STATIONS[k]["label"], callback_data=f"radio_play|{k}")
            for k in keys[i : i + 2]
        ]
        rows.append(row)
    rows.append([InlineKeyboardButton(text=_["CLOSE_BUTTON"], callback_data="close")])
    return InlineKeyboardMarkup(rows)


async def _start_radio_station(
    chat_id: int,
    user_id: int,
    user_name: str,
    station_key: str,
    status_msg: Message,
    _,
    orig_chat_id: int | None = None,
) -> None:
    st = _STATIONS.get(station_key)
    if not st:
        return
    orig_cid = orig_chat_id or chat_id
    query = random.choice(st["queries"])
    try:
        res = await asyncio.wait_for(VideosSearch(query, limit=8).next(), timeout=10.0)
        items = [
            it
            for it in ((res or {}).get("result") or [])
            if isinstance(it, dict) and it.get("id") and it.get("duration")
        ]
    except Exception:
        items = []

    if not items:
        with contextlib.suppress(Exception):
            await status_msg.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ᴛᴜɴᴇ ᴛʜᴀᴛ ʀᴀᴅɪᴏ sᴛᴀᴛɪᴏɴ ʀɪɢʜᴛ ɴᴏᴡ.</b>", parse_mode=ParseMode.HTML)
        return

    random.shuffle(items)
    picked = items[:3]
    await autoplay_on(chat_id)
    if not await is_active_chat(chat_id):
        ok_ass, err_ass = await ensure_assistant_in_chat(chat_id)
        if not ok_ass:
            with contextlib.suppress(Exception):
                await status_msg.edit_text(f"❌ <code>{html.escape(err_ass or 'Assistant unavailable.')}</code>", parse_mode=ParseMode.HTML)
            return

    from AnnieXMedia.utils.database import is_active_chat
    from AnnieXMedia.utils.stream.queue import put_queue

    queued_titles = []
    first_started = await is_active_chat(chat_id)
    for item in picked:
        try:
            details, vid = await YouTube.track(item["id"], videoid=item["id"])
            dur_str = str(details.get("duration_min") or "")
            if not dur_str:
                continue
            dur_sec = time_to_seconds(dur_str)
            if dur_sec and dur_sec > config.DURATION_LIMIT:
                continue
            t_title = str(details.get("title") or item.get("title") or "Track")[:120]
            if not first_started and not queued_titles:
                await stream(
                    _,
                    status_msg,
                    user_id,
                    details,
                    chat_id,
                    user_name,
                    orig_cid,
                    video=False,
                    streamtype="youtube",
                    extra={"dedication": f"📻 {st['label']}"},
                )
                first_started = True
            else:
                await put_queue(
                    chat_id,
                    orig_cid,
                    f"vid_{vid}",
                    t_title.title(),
                    dur_str,
                    user_name,
                    vid,
                    user_id,
                    "audio",
                    extra={"dedication": f"📻 {st['label']}", "thumb": str(details.get("thumb") or "")},
                )
            queued_titles.append(t_title[:38])
        except Exception:
            if not queued_titles:
                continue
            break

    if not queued_titles:
        with contextlib.suppress(Exception):
            await status_msg.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ʟᴏᴀᴅ sᴛᴀᴛɪᴏɴ ᴛʀᴀᴄᴋs.</b>", parse_mode=ParseMode.HTML)
        return

    lines = "\n".join(f"<code>{i + 1}.</code> {html.escape(t)}" for i, t in enumerate(queued_titles))
    with contextlib.suppress(Exception):
        await status_msg.edit_text(
            f"📻 <b>{st['label']} ʀᴀᴅɪᴏ ᴀᴄᴛɪᴠᴀᴛᴇᴅ!</b>\n\n"
            f"{lines}\n\n"
            "<i>♾️ sᴍᴀʀᴛ ᴀᴜᴛᴏᴘʟᴀʏ ʀᴀᴅɪᴏ ɪs ᴏɴ — ᴍᴜsɪᴄ ᴡɪʟʟ ᴋᴇᴇᴘ ғʟᴏᴡɪɴɢ!</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )


@app.on_message(filters.command(["radio", "vibes"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_radio(_, message: Message):
    """Open the One-Tap Vibe Radio menu or tune a station directly (`/radio lofi`)."""
    chat_id = message.chat.id
    lang = await get_lang(chat_id)
    _ = get_string(lang)
    if await is_maintenance() is False:
        if not message.from_user or message.from_user.id not in SUDOERS:
            return await message.reply_text(
                f"{app.mention} is under maintenance.",
                parse_mode=ParseMode.HTML,
            )
    if message.sender_chat:
        return await message.reply_text(_["general_3"])
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if arg in ("on", "off", "enable", "disable", "1", "0", "yes", "no"):
        from AnnieXMedia.plugins.tools.autoplay import cmd_autoplay

        return await cmd_autoplay(_, message)
    if not arg or arg not in _STATIONS:
        return await message.reply_text(
            "📻 <b>ᴀɴɴɪᴇ ᴠɪʙᴇ ʀᴀᴅɪᴏ sᴛᴀᴛɪᴏɴs</b>\n\n"
            "ᴄʜᴏᴏsᴇ ᴀ ᴍᴏᴏᴅ ʙᴇʟᴏᴡ ᴏʀ ᴛʏᴘᴇ <code>/radio lofi</code>, <code>retro</code>, <code>phonk</code>, <code>sad</code>, <code>party</code>, <code>punjabi</code>:",
            parse_mode=ParseMode.HTML,
            reply_markup=_radio_markup(_),
        )

    uid = message.from_user.id if message.from_user else 0
    if await get_playtype(chat_id) != "Everyone" and uid not in SUDOERS:
        if uid not in await _ensure_adminlist(chat_id):
            return await message.reply_text(_["play_4"])

    vc_cid = await get_cmode(chat_id) or chat_id
    st = _STATIONS[arg]
    status_msg = await message.reply_text(
        f"📻 <b>ᴛᴜɴɪɴɢ ɪɴᴛᴏ {st['label']}...</b>", parse_mode=ParseMode.HTML
    )
    uname = (message.from_user.first_name if message.from_user else None) or "Listener"
    await _start_radio_station(vc_cid, uid, uname, arg, status_msg, _, orig_chat_id=chat_id)


@app.on_callback_query(filters.regex(r"^radio_play\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_radio_play(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    if await is_maintenance() is False and callback.from_user.id not in SUDOERS:
        return await callback.answer("Bot is under maintenance.", show_alert=True)
    chat_id = callback.message.chat.id
    lang = await get_lang(chat_id)
    _ = get_string(lang)
    uid = callback.from_user.id
    if await get_playtype(chat_id) != "Everyone" and uid not in SUDOERS:
        if uid not in await _ensure_adminlist(chat_id):
            return await callback.answer("Only admins can start playback here.", show_alert=True)

    station_key = (callback.data or "").split("|", 1)[1].strip().lower()
    st = _STATIONS.get(station_key)
    if not st:
        return await callback.answer("Unknown station.", show_alert=True)

    await callback.answer(f"Tuning {station_key.upper()}...")
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            f"📻 <b>ᴛᴜɴɪɴɢ ɪɴᴛᴏ {st['label']}...</b>", parse_mode=ParseMode.HTML
        )
    vc_cid = await get_cmode(chat_id) or chat_id
    await _start_radio_station(
        vc_cid,
        uid,
        callback.from_user.first_name or "Listener",
        station_key,
        callback.message,
        _,
        orig_chat_id=chat_id,
    )
