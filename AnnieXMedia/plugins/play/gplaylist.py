# Authored By Certified Coders © 2025
"""Collaborative Shared Group Playlists (/gadd, /gplaylist, /gplay, /gremove)."""
import contextlib
import html
import random

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.core.party_sync import (
    add_to_group_playlist,
    get_group_playlist,
    remove_from_group_playlist,
)
from AnnieXMedia.core.webapp_api import enqueue_track_batch
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import get_cmode, get_lang, get_playtype, is_maintenance
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS
from strings import get_string

_PAGE_SZ = 8


def _gplaylist_text(chat_title: str, tracks: list, page: int) -> tuple[str, InlineKeyboardMarkup]:
    total = len(tracks)
    pages = max(1, (total + _PAGE_SZ - 1) // _PAGE_SZ)
    p = max(0, min(page, pages - 1))
    start = p * _PAGE_SZ
    slice_items = tracks[start : start + _PAGE_SZ]
    lines = [
        f"<code>{start + i + 1}.</code> {html.escape(str(t.get('title') or '')[:38])} · <code>{html.escape(str(t.get('duration') or '0:00'))}</code>"
        for i, t in enumerate(slice_items)
    ]
    nav = []
    if p > 0:
        nav.append(InlineKeyboardButton("◀ ᴘʀᴇᴠ", callback_data=f"gpl|pg|{p - 1}"))
    if p + 1 < pages:
        nav.append(InlineKeyboardButton("ɴᴇxᴛ ▶", callback_data=f"gpl|pg|{p + 1}"))
    kb = [
        [
            InlineKeyboardButton("▶ ᴘʟᴀʏ ɢʀᴏᴜᴘ ᴍɪx", callback_data="gpl|play|0"),
            InlineKeyboardButton("🔀 sʜᴜғғʟᴇ ᴘʟᴀʏ", callback_data="gpl|shuf|0"),
        ]
    ]
    if nav:
        kb.append(nav)
    kb.append([InlineKeyboardButton("✖️ ᴄʟᴏsᴇ", callback_data="close")])
    txt = (
        f"🤝 <b>{html.escape(chat_title[:28])} — sʜᴀʀᴇᴅ ᴘʟᴀʏʟɪsᴛ</b> (<code>{total}/100</code>)\n\n"
        + ("\n".join(lines) if lines else "<i>ᴇᴍᴘᴛʏ! ᴜsᴇ /gadd &lt;song&gt; ᴛᴏ ᴀᴅᴅ.</i>")
    )
    return txt, InlineKeyboardMarkup(kb)


async def _check_gplay_perm(chat_id: int, uid: int) -> bool:
    if await get_playtype(chat_id) == "Everyone" or uid in SUDOERS:
        return True
    return uid in await _ensure_adminlist(chat_id)


@app.on_message(filters.command(["gadd", "groupadd"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_gadd(_, message: Message, _lang):
    """Add current VC track or searched song into this group's shared playlist."""
    chat_id = message.chat.id
    if message.sender_chat:
        return await message.reply_text(_lang["general_3"])
    uid = message.from_user.id if message.from_user else 0
    if not await _check_gplay_perm(chat_id, uid):
        return await message.reply_text(_lang["play_4"])
    raw = (message.text or "").split(None, 1)
    query = raw[1].strip() if len(raw) > 1 else ""
    by_name = (message.from_user.first_name if message.from_user else None) or "Member"

    if not query:
        vc_cid = await get_cmode(chat_id) or chat_id
        cur = (db.get(vc_cid) or [None])[0]
        if not isinstance(cur, dict) or not cur.get("vidid"):
            return await message.reply_text(
                "ℹ️ <b>ᴜsᴀɢᴇ :</b> <code>/gadd &lt;song name&gt;</code> (ᴏʀ ʀᴜɴ /gadd ᴡʜɪʟᴇ ᴀ sᴏɴɢ ɪs ᴘʟᴀʏɪɴɢ).",
                parse_mode=ParseMode.HTML,
            )
        track = cur
    else:
        status = await message.reply_text("🔎 <b>sᴇᴀʀᴄʜɪɴɢ ғᴏʀ ɢʀᴏᴜᴘ ᴘʟᴀʏʟɪsᴛ...</b>", parse_mode=ParseMode.HTML)
        try:
            details, vid = await YouTube.track(query)
        except Exception:
            return await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғɪɴᴅ ᴛʜᴀᴛ sᴏɴɢ.</b>", parse_mode=ParseMode.HTML)
        track = {"vidid": vid, "title": details.get("title"), "duration": details.get("duration_min") or "3:30"}
        with contextlib.suppress(Exception):
            await status.delete()

    from AnnieXMedia.core.party_sync import is_track_blocked_for_chat

    if uid not in SUDOERS and await is_track_blocked_for_chat(chat_id, str(track.get("title") or "")):
        return await message.reply_text("🚫 ᴛʜɪs ᴛʀᴀᴄᴋ ɪs ʙʟᴏᴄᴋᴇᴅ ʙʏ ᴛʜᴇ ɢʀᴏᴜᴘ ᴄʟᴇᴀɴ ғɪʟᴛᴇʀ.", parse_mode=ParseMode.HTML)
    ok, msg = await add_to_group_playlist(chat_id, track, by_name)
    emoji = "✅" if ok else "ℹ️"
    await message.reply_text(f"{emoji} <code>{html.escape(msg)}</code>", parse_mode=ParseMode.HTML, reply_markup=close_markup(_lang))


@app.on_message(filters.command(["gplaylist", "groupplaylist", "gplay"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_gplaylist(_, message: Message, _lang):
    """Browse or launch the group's collaborative shared playlist."""
    chat_id = message.chat.id
    tracks = await get_group_playlist(chat_id)
    if message.command[0].lower() == "gplay":
        if await is_maintenance() is False:
            if not message.from_user or message.from_user.id not in SUDOERS:
                return await message.reply_text(f"{app.mention} is under maintenance.", parse_mode=ParseMode.HTML)
        if message.sender_chat:
            return await message.reply_text(_lang["general_3"])
        if not tracks:
            return await message.reply_text("ℹ️ <b>ɢʀᴏᴜᴘ ᴘʟᴀʏʟɪsᴛ ɪs ᴇᴍᴘᴛʏ!</b> ᴜsᴇ <code>/gadd &lt;song&gt;</code>.", parse_mode=ParseMode.HTML)
        uid = message.from_user.id if message.from_user else 0
        if not await _check_gplay_perm(chat_id, uid):
            return await message.reply_text(_lang["play_4"])
        vc_cid = await get_cmode(chat_id) or chat_id
        ok_ass, err_ass = await ensure_assistant_in_chat(vc_cid)
        if not ok_ass:
            return await message.reply_text(f"❌ <code>{html.escape(err_ass or 'Assistant unavailable')}</code>", parse_mode=ParseMode.HTML)
        status = await message.reply_text("⏳ <b>ǫᴜᴇᴜɪɴɢ ɢʀᴏᴜᴘ sʜᴀʀᴇᴅ ᴘʟᴀʏʟɪsᴛ...</b>", parse_mode=ParseMode.HTML)
        u_mention = message.from_user.mention if message.from_user else "Member"
        cnt, err = await enqueue_track_batch(vc_cid, uid, u_mention, tracks, max_count=10, original_chat_id=chat_id)
        if cnt == 0:
            return await status.edit_text(f"❌ <code>{html.escape(err or 'Failed')}</code>", parse_mode=ParseMode.HTML)
        return await status.edit_text(f"🤝 <b>ǫᴜᴇᴜᴇᴅ <code>{cnt}</code> ᴛʀᴀᴄᴋs ғʀᴏᴍ ɢʀᴏᴜᴘ sʜᴀʀᴇᴅ ᴘʟᴀʏʟɪsᴛ!</b>", parse_mode=ParseMode.HTML)

    txt, kb = _gplaylist_text(message.chat.title or "Group", tracks, 0)
    await message.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)


@app.on_message(filters.command(["gremove", "groupremove"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_gremove(_, message: Message, _lang):
    """Remove a track by 1-based index from the group's shared playlist."""
    uid = message.from_user.id if message.from_user else 0
    if not await _check_gplay_perm(message.chat.id, uid):
        return await message.reply_text(_lang["admin_14"])
    arg = message.command[1].strip() if len(message.command or []) > 1 else ""
    if not arg.isdigit():
        return await message.reply_text("❌ ᴜsᴇ <code>/gremove &lt;number&gt;</code>.", parse_mode=ParseMode.HTML)
    ok, msg = await remove_from_group_playlist(message.chat.id, int(arg))
    await message.reply_text(f"{'🗑️' if ok else 'ℹ️'} <code>{html.escape(msg)}</code>", parse_mode=ParseMode.HTML)


@app.on_callback_query(filters.regex(r"^gpl\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_gplaylist(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    if await is_maintenance() is False and callback.from_user.id not in SUDOERS:
        return await callback.answer("Bot is under maintenance.", show_alert=True)
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    act, val = parts[1], parts[2]
    chat_id = callback.message.chat.id
    tracks = await get_group_playlist(chat_id)
    if act == "pg":
        page = int(val) if val.isdigit() else 0
        txt, kb = _gplaylist_text(callback.message.chat.title or "Group", tracks, page)
        await callback.answer()
        with contextlib.suppress(Exception):
            await callback.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=kb)
        return

    if not tracks:
        return await callback.answer("Group playlist is empty!", show_alert=True)
    uid = callback.from_user.id
    if not await _check_gplay_perm(chat_id, uid):
        return await callback.answer("Only admins can start playback.", show_alert=True)
    await callback.answer("Queueing group playlist...")
    play_list = list(tracks)
    if act == "shuf":
        random.shuffle(play_list)
    vc_cid = await get_cmode(chat_id) or chat_id
    ok_ass, err_ass = await ensure_assistant_in_chat(vc_cid)
    if not ok_ass:
        return await callback.message.reply_text(f"❌ <code>{html.escape(err_ass or 'Assistant unavailable')}</code>", parse_mode=ParseMode.HTML)
    cnt, err = await enqueue_track_batch(
        vc_cid, uid, callback.from_user.mention, play_list, max_count=10, original_chat_id=chat_id
    )
    if cnt > 0:
        await callback.message.reply_text(f"🤝 <b>ǫᴜᴇᴜᴇᴅ <code>{cnt}</code> ᴛʀᴀᴄᴋs ғʀᴏᴍ ɢʀᴏᴜᴘ ᴘʟᴀʏʟɪsᴛ!</b>", parse_mode=ParseMode.HTML)
    else:
        await callback.message.reply_text(f"❌ <code>{html.escape(err or 'Failed')}</code>", parse_mode=ParseMode.HTML)
