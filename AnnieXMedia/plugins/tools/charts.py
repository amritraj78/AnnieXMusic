# Authored By Certified Coders © 2025
"""Group Top Charts (/toptracks), Song Vibe (/vibe), & Music Wrapped (/wrapped) commands."""
import contextlib
import html

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.charts import (
    get_group_top_tracks,
    get_wrapped_summary,
    toggle_track_vibe,
)
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import get_authuser_names, get_cmode, get_playtype, is_active_chat
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.formatters import int_to_alpha
from config import BANNED_USERS, OWNER_ID


async def _can_play_in_chat(chat_id: int, uid: int) -> bool:
    if uid == OWNER_ID or uid in SUDOERS:
        return True
    if await get_playtype(chat_id) == "Everyone":
        return True
    with contextlib.suppress(Exception):
        member = await app.get_chat_member(chat_id, uid)
        if member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            return True
    tok = await int_to_alpha(uid)
    return tok in await get_authuser_names(chat_id)


def _format_toptracks_html(chat_title: str, top: list) -> str:
    safe_ct = html.escape(str(chat_title or "ɢʀᴏᴜᴘ")[:48])
    lines = [f"📊 <b>ᴛᴏᴘ ʜɪᴛs ɪɴ {safe_ct}</b>\n"]
    for i, doc in enumerate(top, 1):
        medal = "🥇" if i == 1 else ("🥈" if i == 2 else ("🥉" if i == 3 else f"<b>{i}.</b>"))
        t = html.escape(str(doc.get("title") or "ᴜɴᴋɴᴏᴡɴ")[:54])
        dur = html.escape(str(doc.get("dur") or "0:00"))
        plays = int(doc.get("plays") or 0)
        likes = int(doc.get("likes") or 0)
        lines.append(f"{medal} {t}\n   └ ⏱ <code>{dur}</code> · ▶ <code>{plays}</code> · ❤️ <code>{likes}</code>")
    return "\n".join(lines)


def _charts_markup(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("▶️ ᴘʟᴀʏ #1", callback_data=f"chart_play|1|{chat_id}"),
                InlineKeyboardButton("🔀 ᴘʟᴀʏ ᴛᴏᴘ 5", callback_data=f"chart_play|top5|{chat_id}"),
            ],
            [
                InlineKeyboardButton("🎉 ᴡʀᴀᴘᴘᴇᴅ", callback_data=f"chart_wrapped|{chat_id}"),
                InlineKeyboardButton("❌ ᴄʟᴏsᴇ", callback_data="close"),
            ],
        ]
    )


@app.on_message(filters.command(["toptracks", "charts", "topsongs"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_toptracks(_, message: Message):
    top = await get_group_top_tracks(message.chat.id, limit=10)
    if not top:
        return await message.reply_text(
            "📊 <b>ɴᴏ ᴄʜᴀʀᴛ ᴅᴀᴛᴀ ʏᴇᴛ.</b>\n<i>ᴘʟᴀʏ sᴏᴍᴇ sᴏɴɢs ɪɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ &amp; ᴛᴀᴘ ❤️ ᴠɪʙᴇ ᴛᴏ ʙᴜɪʟᴅ ᴛᴏᴘ ʜɪᴛs!</i>",
            parse_mode=ParseMode.HTML,
        )
    await message.reply_text(
        _format_toptracks_html(message.chat.title, top),
        parse_mode=ParseMode.HTML,
        reply_markup=_charts_markup(message.chat.id),
    )


@app.on_message(filters.command(["vibe", "like"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_vibe(_, message: Message):
    if not message.from_user:
        return
    chat_id = message.chat.id
    playing = db.get(chat_id)
    if not playing or not await is_active_chat(chat_id):
        return await message.reply_text("🎵 <b>ɴᴏ sᴏɴɢ ɪs ᴄᴜʀʀᴇɴᴛʟʏ ᴘʟᴀʏɪɴɢ ɪɴ ᴠᴄ.</b>", parse_mode=ParseMode.HTML)
    res = await toggle_track_vibe(chat_id, playing[0], message.from_user.id)
    icon = "❤️ ᴠɪʙᴇᴅ" if res["liked"] else "🤍 ᴜɴᴠɪʙᴇᴅ"
    await message.reply_text(
        f"{icon} <b>{html.escape(res['title'][:64])}</b>\n"
        f"• <b>ᴠɪʙᴇs :</b> <code>{res['likes']}</code> | <b>ᴘʟᴀʏs :</b> <code>{res['plays']}</code>",
        parse_mode=ParseMode.HTML,
    )


def _format_wrapped_html(chat_title: str, user_name: str, w: dict) -> str:
    top = w.get("top_tracks") or []
    top_song = html.escape(str(top[0].get("title") or "ɴᴏɴᴇ")[:56]) if top else "ɴᴏɴᴇ ʏᴇᴛ"
    top_dj = w.get("top_dj")
    dj_txt = (
        f"{html.escape(str(top_dj.get('name') or 'ᴅᴊ')[:32])} (<code>{int(top_dj.get('tracks_played') or 0)}</code> ᴛʀᴀᴄᴋs)"
        if top_dj
        else "ɴᴏɴᴇ ʏᴇᴛ"
    )
    arc = w.get("arcade") or {}
    return (
        f"🎉 <b>ᴍᴜsɪᴄ ᴡʀᴀᴘᴘᴇᴅ — {html.escape(str(chat_title or 'ɢʀᴏᴜᴘ')[:40])}</b>\n\n"
        "🏟️ <b>ɢʀᴏᴜᴘ sᴛᴀᴛs</b>\n"
        f"• <b>ᴛᴏᴛᴀʟ ᴛʀᴀᴄᴋs ᴘʟᴀʏᴇᴅ :</b> <code>{w['group_plays']}</code>\n"
        f"• <b>ᴛᴏᴛᴀʟ ʟɪsᴛᴇɴɪɴɢ ᴛɪᴍᴇ :</b> <code>{w['group_minutes']:.1f} ᴍɪɴ</code>\n"
        f"• <b>ᴛᴏᴛᴀʟ ❤️ ᴠɪʙᴇs :</b> <code>{w['group_likes']}</code>\n"
        f"• <b>#1 ᴀɴᴛʜᴇᴍ :</b> <code>{top_song}</code>\n"
        f"• <b>ᴛᴏᴘ ᴅᴊ :</b> {dj_txt}\n\n"
        f"👤 <b>ʏᴏᴜʀ sᴛᴀᴛs ({html.escape(user_name[:32])})</b>\n"
        f"• <b>ᴛʀᴀᴄᴋs ʀᴇǫᴜᴇsᴛᴇᴅ :</b> <code>{w['user_tracks']}</code> (<code>{w['user_minutes']:.1f} ᴍɪɴ</code>)\n"
        f"• <b>ᴀʀᴄᴀᴅᴇ &amp; ǫᴜɪᴢ ʀᴀɴᴋ :</b> <code>ʟᴠ {arc.get('level', 1)}</code> · "
        f"<code>{arc.get('xp', 0)} xᴘ</code> · 🔥 <code>{arc.get('streak_days', 0)}ᴅ sᴛʀᴇᴀᴋ</code>"
    )


@app.on_message(filters.command(["wrapped", "mywrapped"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_wrapped(_, message: Message):
    uid = message.from_user.id if message.from_user else 0
    uname = message.from_user.first_name if message.from_user else "Listener"
    w = await get_wrapped_summary(message.chat.id, uid)
    await message.reply_text(
        _format_wrapped_html(message.chat.title, uname, w),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ ᴄʟᴏsᴇ", callback_data="close")]]),
    )


@app.on_callback_query(filters.regex(r"^chart_wrapped\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_chart_wrapped(_, callback: CallbackQuery):
    try:
        chat_id = int((callback.data or "").split("|", 1)[1])
    except ValueError:
        return await callback.answer()
    if not callback.message or callback.message.chat.id != chat_id:
        return await callback.answer("ᴜɴᴀᴜᴛʜᴏʀɪᴢᴇᴅ ᴄʜᴀᴛ.", show_alert=True)
    uid = callback.from_user.id if callback.from_user else 0
    uname = callback.from_user.first_name if callback.from_user else "Listener"
    w = await get_wrapped_summary(chat_id, uid)
    with contextlib.suppress(Exception):
        await callback.answer("🎉 ᴡʀᴀᴘᴘᴇᴅ")
    await callback.edit_message_text(
        _format_wrapped_html(callback.message.chat.title, uname, w),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ ᴄʟᴏsᴇ", callback_data="close")]]),
    )


@app.on_callback_query(filters.regex(r"^chart_play\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_chart_play(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    mode, raw_cid = parts[1], parts[2]
    try:
        chat_id = int(raw_cid)
    except ValueError:
        return await callback.answer()
    if callback.message.chat.id != chat_id:
        return await callback.answer("ᴜɴᴀᴜᴛʜᴏʀɪᴢᴇᴅ ᴄʜᴀᴛ.", show_alert=True)
    uid = callback.from_user.id
    if not await _can_play_in_chat(chat_id, uid):
        return await callback.answer("🚫 ᴏɴʟʏ ᴀᴅᴍɪɴs/ᴀᴜᴛʜ ᴜsᴇʀs ᴄᴀɴ ᴘʟᴀʏ ʜᴇʀᴇ.", show_alert=True)

    limit = 1 if mode == "1" else 5
    top = await get_group_top_tracks(chat_id, limit=limit)
    if not top:
        return await callback.answer("📊 ᴄʜᴀʀᴛ ɪs ᴇᴍᴘᴛʏ.", show_alert=True)

    with contextlib.suppress(Exception):
        await callback.answer(f"▶️ ǫᴜᴇᴜɪɴɢ ᴛᴏᴘ {len(top)} ᴄʜᴀʀᴛ ᴛʀᴀᴄᴋ(s)...")

    from AnnieXMedia.core.webapp_api import enqueue_track_batch

    vc_cid = (await get_cmode(chat_id)) or chat_id
    items = [{"vidid": str(d.get("vidid") or ""), "title": str(d.get("title") or "Track"), "duration": str(d.get("dur") or "3:30")} for d in top]
    count, err = await enqueue_track_batch(
        vc_cid, uid, callback.from_user.mention, items, max_count=limit, original_chat_id=chat_id
    )
    if count == 0:
        return await callback.message.reply_text(
            f"❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ᴘʟᴀʏ ᴄʜᴀʀᴛs :</b> <code>{html.escape(str(err or 'ғᴀɪʟᴇᴅ'))}</code>",
            parse_mode=ParseMode.HTML,
        )
    await callback.message.reply_text(
        f"✅ <b>ǫᴜᴇᴜᴇᴅ <code>{count}</code> ᴛᴏᴘ ᴄʜᴀʀᴛ ᴛʀᴀᴄᴋ(s)</b> ʙʏ {callback.from_user.mention}!",
        parse_mode=ParseMode.HTML,
    )
