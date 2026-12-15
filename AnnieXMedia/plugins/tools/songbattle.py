# Authored By Certified Coders © 2025
"""Live Group Song Battle (/songbattle): 2-track group poll whose winner auto-plays in VC + XP."""
import asyncio
import contextlib
import html
import random
import re
import time
from typing import Any, Dict

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.core.charts import update_arcade_profile
from AnnieXMedia.core.party_sync import schedule_quest_action
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.core.track_cache import track_cachedb
from AnnieXMedia.utils.database import get_cmode, get_lang
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.stream.stream import stream
import config
from config import BANNED_USERS
from strings import get_string

_ACTIVE_BATTLES: Dict[int, Dict[str, Any]] = {}
_BATTLE_DURATION = 25.0


def _battle_markup(bid: str, t1: str, t2: str, c1: int, c2: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"1️⃣ {t1[:22]} ({c1})", callback_data=f"sbattle|{bid}|0")],
            [InlineKeyboardButton(f"2️⃣ {t2[:22]} ({c2})", callback_data=f"sbattle|{bid}|1")],
            [InlineKeyboardButton("✖ ᴄᴀɴᴄᴇʟ", callback_data=f"sbattle|{bid}|x")],
        ]
    )


def _battle_panel_text(t1: str, d1: str, t2: str, d2: str, remaining: int) -> str:
    return (
        f"⚔️ <b>ɢʀᴏᴜᴘ ꜱᴏɴɢ ʙᴀᴛᴛʟᴇ!</b>  ·  ⏱️ <code>{remaining}s</code>\n\n"
        f"• <b>1️⃣ :</b> <code>{html.escape(t1)}</code> (<code>{html.escape(d1)}</code>)\n"
        f"• <b>2️⃣ :</b> <code>{html.escape(t2)}</code> (<code>{html.escape(d2)}</code>)\n\n"
        "ᴛᴀᴘ ᴛᴏ ᴠᴏᴛᴇ! ᴡɪɴɴᴇʀ ᴘʟᴀʏꜱ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ɪɴ ᴠᴄ."
    )


async def _pick_default_pair() -> tuple[str, str]:
    docs = []
    with contextlib.suppress(Exception):
        async for d in track_cachedb.find({"mode": "audio"}).limit(20):
            if d.get("vidid"):
                docs.append(str(d["vidid"]))
    if len(docs) >= 2:
        a, b = random.sample(docs, 2)
        return a, b
    return random.sample(["Kesariya", "Tum Hi Ho", "Apna Bana Le", "Chaleya", "O Maahi", "Heeriye"], 2)


async def _finish_battle(chat_id: int, bid: str, panel: Message) -> None:
    try:
        remaining = int(_BATTLE_DURATION)
        while remaining > 0:
            step = min(5, remaining)
            await asyncio.sleep(step)
            remaining -= step
            b = _ACTIVE_BATTLES.get(chat_id)
            if not b or b.get("id") != bid:
                return
            if remaining in (15, 10, 5):
                c1 = sum(1 for v in b["votes"].values() if v == 0)
                c2 = sum(1 for v in b["votes"].values() if v == 1)
                t1 = str(b["tracks"][0].get("title") or "Song 1")[:42]
                t2 = str(b["tracks"][1].get("title") or "Song 2")[:42]
                d1 = str(b["tracks"][0].get("duration_min") or "0:00")
                d2 = str(b["tracks"][1].get("duration_min") or "0:00")
                with contextlib.suppress(Exception):
                    await panel.edit_text(
                        _battle_panel_text(t1, d1, t2, d2, remaining),
                        parse_mode=ParseMode.HTML,
                        reply_markup=_battle_markup(bid, t1, t2, c1, c2),
                    )
    except asyncio.CancelledError:
        return
    b = _ACTIVE_BATTLES.get(chat_id)
    if not b or b.get("id") != bid:
        return
    _ACTIVE_BATTLES.pop(chat_id, None)

    v0 = [uid for uid, choice in b["votes"].items() if choice == 0]
    v1 = [uid for uid, choice in b["votes"].items() if choice == 1]
    win_idx = 0 if len(v0) >= len(v1) else 1
    winner = b["tracks"][win_idx]
    win_voters = v0 if win_idx == 0 else v1

    async def _award_voter(uid: int):
        with contextlib.suppress(Exception):
            await update_arcade_profile(uid, b["names"].get(uid, "Voter"), "battle", 30)
            schedule_quest_action(uid, "quiz", b["names"].get(uid, "Voter"))

    await asyncio.gather(*(_award_voter(uid) for uid in win_voters[:15]))

    vc_cid = b["vc_chat_id"]
    w_title = html.escape(str(winner.get("title") or "Track")[:52])
    with contextlib.suppress(Exception):
        await panel.edit_text(
            f"🏆 <b>ꜱᴏɴɢ ʙᴀᴛᴛʟᴇ ᴡɪɴɴᴇʀ!</b> (<code>{len(v0)} ᴠꜱ {len(v1)}</code>)\n\n"
            f"• <b>ᴡɪɴɴɪɴɢ ᴛʀᴀᴄᴋ :</b> <code>{w_title}</code>\n"
            "• ǫᴜᴇᴜɪɴɢ ɴᴏᴡ ɪɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ (+xᴘ ᴛᴏ ᴡɪɴɴɪɴɢ ᴠᴏᴛᴇʀꜱ)!",
            parse_mode=ParseMode.HTML,
        )

    with contextlib.suppress(Exception):
        ok_ass, _err = await ensure_assistant_in_chat(vc_cid)
        if not ok_ass:
            return
        _ = get_string(await get_lang(chat_id))
        await stream(
            _,
            panel,
            b["starter_id"] or chat_id,
            winner,
            vc_cid,
            "⚔️ Battle Winner",
            chat_id,
            video=False,
            streamtype="youtube",
            extra={"dedication": f"⚔️ Battle Winner ({len(win_voters)} votes)"},
        )


@app.on_message(filters.command(["songbattle", "battle"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_songbattle(_, message: Message):
    """Start a 25s group poll between 2 tracks with live countdown timer."""
    chat_id = message.chat.id
    if chat_id in _ACTIVE_BATTLES:
        return await message.reply_text("⚔️ <b>ᴀ ꜱᴏɴɢ ʙᴀᴛᴛʟᴇ ɪꜱ ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ ɪɴ ᴛʜɪꜱ ɢʀᴏᴜᴘ!</b>", parse_mode=ParseMode.HTML)

    _ACTIVE_BATTLES[chat_id] = {"id": "preparing", "votes": {}, "names": {}, "tracks": [{}, {}]}
    try:
        raw = (message.text or "").split(None, 1)
        body = raw[1].strip() if len(raw) > 1 else ""
        if re.search(r"\s+vs\s+", body, re.IGNORECASE):
            parts = re.split(r"\s+vs\s+", body, maxsplit=1, flags=re.IGNORECASE)
            if len(parts) < 2 or not parts[0].strip() or not parts[1].strip():
                _ACTIVE_BATTLES.pop(chat_id, None)
                return await message.reply_text("❌ ᴜsᴇ <code>/songbattle Song A vs Song B</code>.", parse_mode=ParseMode.HTML)
            q1, q2 = parts[0].strip(), parts[1].strip()
        elif "|" in body:
            q1, q2 = [x.strip() for x in body.split("|", 1)]
        else:
            q1, q2 = await _pick_default_pair()

        prep = await message.reply_text("⚔️ <b>ꜱᴇᴛᴛɪɴɢ ᴜᴘ ꜱᴏɴɢ ʙᴀᴛᴛʟᴇ...</b>", parse_mode=ParseMode.HTML)
        try:
            (d1, _), (d2, _) = await asyncio.gather(YouTube.track(q1), YouTube.track(q2))
        except Exception:
            _ACTIVE_BATTLES.pop(chat_id, None)
            return await prep.edit_text(
                "❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ʟᴏᴀᴅ ʙᴏᴛʜ ꜱᴏɴɢꜱ.</b>\nᴛʀʏ : <code>/songbattle Kesariya vs Tum Hi Ho</code>",
                parse_mode=ParseMode.HTML,
            )

        for d in (d1, d2):
            if not d.get("duration_min") or time_to_seconds(d["duration_min"]) > config.DURATION_LIMIT:
                _ACTIVE_BATTLES.pop(chat_id, None)
                return await prep.edit_text(
                    "⚠️ <b>ʙᴏᴛʜ ᴛʀᴀᴄᴋꜱ ᴍᴜꜱᴛ ʙᴇ ɴᴏɴ-ʟɪᴠᴇ &amp; ᴡɪᴛʜɪɴ ᴅᴜʀᴀᴛɪᴏɴ ʟɪᴍɪᴛ.</b>",
                    parse_mode=ParseMode.HTML,
                )

        if len(_ACTIVE_BATTLES) >= 64:
            _ACTIVE_BATTLES.pop(next(iter(_ACTIVE_BATTLES)), None)
        vc_cid = await get_cmode(chat_id) or chat_id
        bid = f"{int(time.time())}_{random.randint(10, 99)}"
        t1 = str(d1.get("title") or q1)[:42]
        t2 = str(d2.get("title") or q2)[:42]
        panel = await prep.edit_text(
            _battle_panel_text(t1, str(d1["duration_min"]), t2, str(d2["duration_min"]), int(_BATTLE_DURATION)),
            parse_mode=ParseMode.HTML,
            reply_markup=_battle_markup(bid, t1, t2, 0, 0),
        )
        task = spawn_task(_finish_battle(chat_id, bid, panel), name=f"battle_{chat_id}")
        _ACTIVE_BATTLES[chat_id] = {
            "id": bid,
            "tracks": [d1, d2],
            "vc_chat_id": vc_cid,
            "starter_id": message.from_user.id if message.from_user else 0,
            "votes": {},
            "names": {},
            "task": task,
        }
    except Exception:
        _ACTIVE_BATTLES.pop(chat_id, None)
        raise


@app.on_callback_query(filters.regex(r"^sbattle\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_songbattle(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    bid, raw_idx = parts[1], parts[2]
    chat_id = callback.message.chat.id
    b = _ACTIVE_BATTLES.get(chat_id)
    if not b or b.get("id") != bid:
        return await callback.answer("⏰ ʙᴀᴛᴛʟᴇ ᴀʟʀᴇᴀᴅʏ ᴇɴᴅᴇᴅ!", show_alert=True)
    if raw_idx == "x":
        from AnnieXMedia.misc import SUDOERS
        uid = callback.from_user.id
        if uid != b.get("starter_id") and uid not in SUDOERS:
            return await callback.answer("🚫 ᴏɴʟʏ ꜱᴛᴀʀᴛᴇʀ ᴄᴀɴ ᴄᴀɴᴄᴇʟ.", show_alert=True)
        _ACTIVE_BATTLES.pop(chat_id, None)
        if b.get("task") and not b["task"].done():
            b["task"].cancel()
        await callback.answer("ᴄᴀɴᴄᴇʟʟᴇᴅ.")
        with contextlib.suppress(Exception):
            await callback.edit_message_text("🚫 <b>ꜱᴏɴɢ ʙᴀᴛᴛʟᴇ ᴄᴀɴᴄᴇʟʟᴇᴅ.</b>", parse_mode=ParseMode.HTML)
        return
    idx = 0 if raw_idx == "0" else 1
    uid = callback.from_user.id
    b["votes"][uid] = idx
    b["names"][uid] = callback.from_user.first_name or "Voter"
    c1 = sum(1 for v in b["votes"].values() if v == 0)
    c2 = sum(1 for v in b["votes"].values() if v == 1)
    t1 = str(b["tracks"][0].get("title") or "Song 1")[:42]
    t2 = str(b["tracks"][1].get("title") or "Song 2")[:42]
    await callback.answer(f"✅ ᴠᴏᴛᴇᴅ #{idx + 1}!")
    with contextlib.suppress(Exception):
        await callback.edit_message_reply_markup(_battle_markup(bid, t1, t2, c1, c2))
