# Authored By Certified Coders © 2025
"""Democratic member Vote-to-Skip (/voteskip) with per-track reset on transitions."""
import contextlib
import hashlib
import html
from typing import Dict, Set

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import (
    get_cmode,
    get_lang,
    get_upvote_count,
    group_assistant,
    is_active_chat,
    music_on,
    set_loop,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS
from strings import get_string

_VOTESKIP_STATE: Dict[int, dict] = {}
_VOTESKIP_INFLIGHT: Set[int] = set()


def _track_token(track: dict) -> str:
    raw = f"{track.get('vidid', '')}:{track.get('file', '')}:{track.get('title', '')}"
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:8]


def clear_voteskip(chat_id: int) -> None:
    """Reset active vote-skip state when a group changes or stops tracks."""
    _VOTESKIP_STATE.pop(chat_id, None)


def _vote_markup(chat_id: int, tok: str, count: int, needed: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(text=f"🗳️ ᴠᴏᴛᴇ sᴋɪᴘ ({count}/{needed})", callback_data=f"vs_vote|{chat_id}|{tok}")]]
    )


async def _trigger_voted_skip(chat_id: int, orig_chat_id: int, track_title: str, voters_count: int) -> None:
    if chat_id in _VOTESKIP_INFLIGHT:
        return
    _VOTESKIP_INFLIGHT.add(chat_id)
    try:
        clear_voteskip(chat_id)
        assistant = await group_assistant(StreamController, chat_id)
        if assistant is None:
            return
        await set_loop(chat_id, 0)
        await StreamController.play(assistant, chat_id)
        if await is_active_chat(chat_id):
            await music_on(chat_id)
        safe_t = html.escape(str(track_title or "Track")[:42])
        with contextlib.suppress(Exception):
            await app.send_message(
                orig_chat_id,
                f"🗳️ <b>ᴠᴏᴛᴇ sᴋɪᴘ ᴘᴀssᴇᴅ!</b> (<code>{voters_count} ᴠᴏᴛᴇs</code>)\n• <b>sᴋɪᴘᴘᴇᴅ :</b> <code>{safe_t}</code>",
                parse_mode=ParseMode.HTML,
            )
    finally:
        _VOTESKIP_INFLIGHT.discard(chat_id)


@app.on_message(filters.command(["voteskip", "cvoteskip"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_voteskip(client, message: Message, _):
    """Allow any group member to vote to skip the current Voice Chat track."""
    if not message.from_user:
        return
    is_cplay = message.command[0].lower().startswith("c")
    if is_cplay:
        chat_id = await get_cmode(message.chat.id)
        if chat_id is None:
            return await message.reply_text(_["setting_7"])
    else:
        chat_id = message.chat.id

    if not await is_active_chat(chat_id):
        return await message.reply_text(_["general_5"])
    playing = db.get(chat_id)
    if not playing or not isinstance(playing[0], dict):
        return await message.reply_text(_["queue_2"])

    track = playing[0]
    tok = _track_token(track)
    needed = max(1, int(await get_upvote_count(message.chat.id)))
    if len(_VOTESKIP_STATE) > 1024:
        _VOTESKIP_STATE.clear()
    st = _VOTESKIP_STATE.get(chat_id)
    if not st or st.get("tok") != tok:
        st = {"tok": tok, "voters": set()}
        _VOTESKIP_STATE[chat_id] = st
    voters: Set[int] = st["voters"]
    uid = message.from_user.id
    already = uid in voters
    voters.add(uid)

    title = str(track.get("title") or "Unknown")[:42]
    if len(voters) >= needed:
        vote_total = len(voters)
        clear_voteskip(chat_id)
        await _trigger_voted_skip(chat_id, message.chat.id, title, vote_total)
        return

    note = "ʏᴏᴜ ᴀʟʀᴇᴀᴅʏ ᴠᴏᴛᴇᴅ ғᴏʀ ᴛʜɪs sᴏɴɢ." if already else f"{message.from_user.mention} ᴠᴏᴛᴇᴅ ᴛᴏ sᴋɪᴘ!"
    await message.reply_text(
        f"🗳️ <b>ᴠᴏᴛᴇ ᴛᴏ sᴋɪᴘ</b>\n\n"
        f"• <b>ᴛʀᴀᴄᴋ :</b> <code>{html.escape(title)}</code>\n"
        f"• <b>ᴘʀᴏɢʀᴇss :</b> <code>{len(voters)}/{needed} ᴠᴏᴛᴇs</code>\n"
        f"• {note}",
        parse_mode=ParseMode.HTML,
        reply_markup=_vote_markup(chat_id, tok, len(voters), needed),
    )


@app.on_callback_query(filters.regex(r"^vs_vote\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_voteskip(client, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    try:
        chat_id = int(parts[1])
    except ValueError:
        return await callback.answer("Invalid vote target.", show_alert=True)
    tok = parts[2]

    allowed = {callback.message.chat.id}
    cmode_id = await get_cmode(callback.message.chat.id)
    if cmode_id:
        allowed.add(cmode_id)
    if chat_id not in allowed:
        return await callback.answer("Unauthorized chat vote.", show_alert=True)

    playing = db.get(chat_id)
    if not await is_active_chat(chat_id) or not playing or _track_token(playing[0]) != tok:
        return await callback.answer("⏰ Track already changed.", show_alert=True)
    if chat_id in _VOTESKIP_INFLIGHT:
        return await callback.answer("⏭️ Skip already in progress...")

    st = _VOTESKIP_STATE.get(chat_id)
    if not st or st.get("tok") != tok:
        st = {"tok": tok, "voters": set()}
        _VOTESKIP_STATE[chat_id] = st
    voters: Set[int] = st["voters"]
    uid = callback.from_user.id
    if uid in voters:
        voters.remove(uid)
        msg = f"Vote removed ({len(voters)})"
    else:
        voters.add(uid)
        msg = f"Voted ({len(voters)})"

    needed = max(1, int(await get_upvote_count(callback.message.chat.id)))
    if len(voters) >= needed:
        vote_total = len(voters)
        clear_voteskip(chat_id)
        title = str(playing[0].get("title") or "Track")[:42]
        await callback.answer("🗳️ Vote skip passed!")
        with contextlib.suppress(Exception):
            await callback.message.delete()
        await _trigger_voted_skip(chat_id, callback.message.chat.id, title, vote_total)
        return

    await callback.answer(msg)
    lang = await get_lang(callback.message.chat.id)
    _ = get_string(lang)
    title = str(playing[0].get("title") or "Unknown")[:42]
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            f"🗳️ <b>ᴠᴏᴛᴇ ᴛᴏ sᴋɪᴘ</b>\n\n"
            f"• <b>ᴛʀᴀᴄᴋ :</b> <code>{html.escape(title)}</code>\n"
            f"• <b>ᴘʀᴏɢʀᴇss :</b> <code>{len(voters)}/{needed} ᴠᴏᴛᴇs</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_vote_markup(chat_id, tok, len(voters), needed),
        )
