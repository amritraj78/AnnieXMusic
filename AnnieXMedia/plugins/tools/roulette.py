# Authored By Certified Coders © 2025
"""Mystery Song Roulette (/roulette): plays a hidden song in VC and awards XP to the first guesser."""
import asyncio
import contextlib
import html
import random
import time
import uuid
from typing import Any, Dict, List

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from youtubesearchpython.aio import VideosSearch

import config
from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.core.charts import update_arcade_profile
from AnnieXMedia.core.party_sync import schedule_quest_action
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import get_cmode, get_lang, get_playtype, is_maintenance
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.stream.stream import stream
from config import BANNED_USERS
from strings import get_string

_ACTIVE_ROULETTE: Dict[int, Dict[str, Any]] = {}
_MOOD_POOLS = {
    "hindi": "Top Bollywood Romantic Hits Songs",
    "lofi": "Popular Hindi Lofi Slowed Songs",
    "pop": "Global Top Pop Hits Songs",
    "punjabi": "Superhit Punjabi Dance Songs",
    "retro": "90s Bollywood Evergreen Hit Songs",
    "phonk": "Trending Phonk Workout Hits",
}


def _short_title(raw: str) -> str:
    txt = str(raw or "Track").split("|")[0].split("(")[0].strip()
    return (txt or raw)[:44]


def _roulette_markup(vc_cid: int, round_id: str, options: List[str]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"{i + 1}. {opt[:38]}", callback_data=f"roul|{vc_cid}|{round_id}|{i}")]
        for i, opt in enumerate(options)
    ]
    rows.append([InlineKeyboardButton(text="👁️ ʀᴇᴠᴇᴀʟ (ᴀᴅᴍɪɴ)", callback_data=f"roul_rev|{vc_cid}|{round_id}")])
    return InlineKeyboardMarkup(rows)


async def _auto_reveal_roulette(vc_cid: int, orig_cid: int, round_id: str, delay: float = 45.0) -> None:
    try:
        remaining = int(delay)
        while remaining > 0:
            step = min(15, remaining)
            await asyncio.sleep(step)
            remaining -= step
            st = _ACTIVE_ROULETTE.get(vc_cid)
            if not st or st.get("round_id") != round_id:
                return
    except asyncio.CancelledError:
        return
    st = _ACTIVE_ROULETTE.get(vc_cid)
    if not st or st.get("round_id") != round_id:
        return
    _ACTIVE_ROULETTE.pop(vc_cid, None)
    cur = (db.get(vc_cid) or [None])[0]
    if isinstance(cur, dict) and cur.get("vidid") == st.get("vidid"):
        cur["mystery"] = False
    with contextlib.suppress(Exception):
        await st["msg"].edit_text(
            f"⏰ <b>ᴍʏꜱᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ ᴛɪᴍᴇ'ꜱ ᴜᴘ!</b>\n\n"
            f"• <b>ᴛʜᴇ ꜱᴇᴄʀᴇᴛ ꜱᴏɴɢ ᴡᴀꜱ :</b> <code>{html.escape(st['answer_title'])}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(filters.command(["roulette", "croulette", "mysteryplay"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_roulette(_, message: Message):
    """Stream a secret track with hidden title in VC and let members guess for XP."""
    orig_cid = message.chat.id
    _ = get_string(await get_lang(orig_cid))
    if await is_maintenance() is False and (not message.from_user or message.from_user.id not in SUDOERS):
        return await message.reply_text(f"{app.mention} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ.", parse_mode=ParseMode.HTML)
    if message.sender_chat:
        return await message.reply_text(_["general_3"])

    uid = message.from_user.id if message.from_user else 0
    if await get_playtype(orig_cid) != "Everyone" and uid not in SUDOERS:
        if uid not in await _ensure_adminlist(orig_cid):
            return await message.reply_text(_["play_4"])

    cmd = (message.command[0] if message.command else "").lower()
    if cmd == "croulette":
        vc_cid = await get_cmode(orig_cid)
        if vc_cid is None:
            return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))
    else:
        vc_cid = orig_cid

    if vc_cid in _ACTIVE_ROULETTE:
        return await message.reply_text("🎰 <b>ᴀ ᴍʏꜱᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ ʀᴏᴜɴᴅ ɪꜱ ᴀʟʀᴇᴀᴅʏ ᴀᴄᴛɪᴠᴇ!</b>", parse_mode=ParseMode.HTML)

    if len(_ACTIVE_ROULETTE) > 256:
        _ACTIVE_ROULETTE.clear()
    sentinel = {"round_id": "preparing", "orig_cid": orig_cid, "created_at": time.time()}
    _ACTIVE_ROULETTE[vc_cid] = sentinel

    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    mood_q = _MOOD_POOLS.get(arg) or (f"{arg} hit songs" if arg else random.choice(list(_MOOD_POOLS.values())))

    try:
        status = await message.reply_text("🎰 <b>sᴘɪɴɴɪɴɢ ᴍʏsᴛᴇʀʏ sᴏɴɢ ʀᴏᴜʟᴇᴛᴛᴇ...</b>", parse_mode=ParseMode.HTML)
        try:
            res = await asyncio.wait_for(VideosSearch(mood_q, limit=10).next(), timeout=10.0)
            items = [it for it in ((res or {}).get("result") or []) if isinstance(it, dict) and it.get("id") and it.get("title")]
        except Exception:
            items = []

        if len(items) < 4:
            return await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғᴇᴛᴄʜ ᴇɴᴏᴜɢʜ ʀᴏᴜʟᴇᴛᴛᴇ ᴛʀᴀᴄᴋs ʀɪɢʜᴛ ɴᴏᴡ.</b>", parse_mode=ParseMode.HTML)

        random.shuffle(items)
        chosen = items[0]
        decoys = [_short_title(x.get("title", "Mystery Hit")) for x in items[1:4]]

        try:
            details, vid = await YouTube.track(chosen["id"], videoid=chosen["id"])
        except Exception:
            return await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ʟᴏᴀᴅ ʀᴏᴜʟᴇᴛᴛᴇ ᴛʀᴀᴄᴋ.</b>", parse_mode=ParseMode.HTML)

        if not details.get("duration_min"):
            return await status.edit_text("⚠️ <b>ʀᴏᴜʟᴇᴛᴛᴇ ᴘɪᴄᴋᴇᴅ ᴀ ʟɪᴠᴇ sᴛʀᴇᴀᴍ — ᴛʀʏ ᴀɢᴀɪɴ.</b>", parse_mode=ParseMode.HTML)
        dur_sec = time_to_seconds(details["duration_min"])
        if dur_sec and dur_sec > config.DURATION_LIMIT:
            return await status.edit_text(_["play_6"].format(config.DURATION_LIMIT_MIN, app.mention), parse_mode=ParseMode.HTML)

        ok_ass, err_ass = await ensure_assistant_in_chat(vc_cid)
        if not ok_ass:
            return await status.edit_text(f"❌ <code>{html.escape(err_ass or 'Assistant unavailable')}</code>", parse_mode=ParseMode.HTML)

        answer_title = _short_title(details.get("title") or chosen.get("title") or "Unknown Song")
        options = decoys + [answer_title]
        random.shuffle(options)
        correct_idx = options.index(answer_title)
        round_id = uuid.uuid4().hex[:8]

        try:
            await stream(
                _,
                status,
                uid,
                details,
                vc_cid,
                "🎰 Mystery Roulette",
                orig_cid,
                video=False,
                streamtype="youtube",
                extra={
                    "mystery": True,
                    "dedication": "🎰 Mystery Song Roulette — Guess to win +25 XP!",
                    "insert_next": True,
                },
            )
        except Exception as exc:
            err = str(exc) if type(exc).__name__ == "AssistantErr" else _["general_2"].format(type(exc).__name__)
            return await status.edit_text(err, parse_mode=ParseMode.HTML)

        with contextlib.suppress(Exception):
            await status.delete()

        q_len = len(db.get(vc_cid) or [])
        hint_note = (
            "🎧 ʟɪꜱᴛᴇɴ ᴛᴏ ᴛʜᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴀɴᴅ ɢᴜᴇꜱꜱ ᴛʜᴇ ꜱᴏɴɢ!"
            if q_len <= 1
            else "⏳ ǫᴜᴇᴜᴇᴅ ɴᴇxᴛ ᴀꜱ #1 — ɢᴜᴇꜱꜱ ᴡʜᴇɴ ɪᴛ ᴘʟᴀʏꜱ!"
        )
        prompt_msg = await app.send_message(
            orig_cid,
            f"🎰 <b>ᴍʏꜱᴛᴇʀʏ ꜱᴏɴɢ ʀᴏᴜʟᴇᴛᴛᴇ</b>\n\n"
            f"{hint_note}\n"
            f"• <b>ʀᴇᴡᴀʀᴅ :</b> <code>+25 xᴘ</code> ꜰᴏʀ ꜰɪʀꜱᴛ ᴄᴏʀʀᴇᴄᴛ ɢᴜᴇꜱꜱ!\n"
            f"• <b>ᴛɪᴍᴇʀ :</b> <code>45s</code> · ᴛɪᴛʟᴇ ʜɪᴅᴅᴇɴ ɪɴ /queue &amp; ᴍɪɴɪ ᴀᴘᴘ.",
            parse_mode=ParseMode.HTML,
            reply_markup=_roulette_markup(vc_cid, round_id, options),
        )

        roul_task = spawn_task(_auto_reveal_roulette(vc_cid, orig_cid, round_id), name=f"roul_{vc_cid}_{round_id}")
        _ACTIVE_ROULETTE[vc_cid] = {
            "round_id": round_id,
            "orig_cid": orig_cid,
            "vidid": vid,
            "answer_title": answer_title,
            "correct_idx": correct_idx,
            "options": options,
            "guessed_users": set(),
            "msg": prompt_msg,
            "created_at": time.time(),
            "task": roul_task,
        }
    finally:
        if _ACTIVE_ROULETTE.get(vc_cid) is sentinel:
            _ACTIVE_ROULETTE.pop(vc_cid, None)


@app.on_callback_query(filters.regex(r"^roul(?:_rev)?\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_roulette(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    prefix = parts[0]
    try:
        vc_cid = int(parts[1])
    except (IndexError, ValueError):
        return await callback.answer()

    st = _ACTIVE_ROULETTE.get(vc_cid)
    round_id = parts[2] if len(parts) > 2 else ""
    if not st or st.get("round_id") != round_id or st.get("orig_cid") != callback.message.chat.id:
        return await callback.answer("⏰ ᴛʜɪꜱ ᴍʏꜱᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ ʀᴏᴜɴᴅ ᴀʟʀᴇᴀᴅʏ ᴇɴᴅᴇᴅ.", show_alert=True)

    uid = callback.from_user.id
    if prefix == "roul_rev":
        is_admin = (uid in SUDOERS) or (uid in await _ensure_adminlist(callback.message.chat.id))
        if not is_admin:
            return await callback.answer("🚫 ᴏɴʟʏ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ʀᴇᴠᴇᴀʟ ᴇᴀʀʟʏ.", show_alert=True)
        _ACTIVE_ROULETTE.pop(vc_cid, None)
        if st.get("task") and not st["task"].done():
            st["task"].cancel()
        cur = (db.get(vc_cid) or [None])[0]
        if isinstance(cur, dict) and cur.get("vidid") == st.get("vidid"):
            cur["mystery"] = False
        await callback.answer("👁️ ʀᴇᴠᴇᴀʟᴇᴅ!")
        with contextlib.suppress(Exception):
            await callback.edit_message_text(
                f"👁️ <b>ʀᴏᴜʟᴇᴛᴛᴇ ʀᴇᴠᴇᴀʟᴇᴅ ʙʏ {callback.from_user.mention}</b>\n\n"
                f"• <b>ꜱᴏɴɢ :</b> <code>{html.escape(st['answer_title'])}</code>",
                parse_mode=ParseMode.HTML,
            )
        return

    if len(parts) != 4 or not parts[3].isdigit():
        return await callback.answer()
    choice_idx = int(parts[3])
    guessed: set = st.setdefault("guessed_users", set())
    if uid in guessed:
        return await callback.answer("⚠️ ʏᴏᴜ ᴀʟʀᴇᴀᴅʏ ɢᴜᴇꜱꜱᴇᴅ ᴛʜɪꜱ ʀᴏᴜɴᴅ!", show_alert=True)
    guessed.add(uid)

    if choice_idx != int(st["correct_idx"]):
        return await callback.answer("❌ ɴᴏᴛ ᴛʜᴀᴛ ᴏɴᴇ! ᴋᴇᴇᴘ ʟɪꜱᴛᴇɴɪɴɢ!", show_alert=False)

    _ACTIVE_ROULETTE.pop(vc_cid, None)
    if st.get("task") and not st["task"].done():
        st["task"].cancel()
    cur = (db.get(vc_cid) or [None])[0]
    if isinstance(cur, dict) and cur.get("vidid") == st.get("vidid"):
        cur["mystery"] = False

    uname = callback.from_user.first_name or "Winner"
    await update_arcade_profile(uid, uname, "roulette", 25, quiz_win=True)
    schedule_quest_action(uid, "quiz", uname)
    await callback.answer("🎉 CORRECT! +25 XP!", show_alert=True)
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            f"🎉 <b>ᴍʏsᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ ᴡɪɴɴᴇʀ!</b>\n\n"
            f"• <b>ᴡɪɴɴᴇʀ :</b> {callback.from_user.mention} (<code>+25 xᴘ</code>)\n"
            f"• <b>sᴏɴɢ :</b> <code>{html.escape(st['answer_title'])}</code>",
            parse_mode=ParseMode.HTML,
        )
