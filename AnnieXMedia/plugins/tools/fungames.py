# Authored By Certified Coders © 2025
"""Group chat multiplayer games: /rps (Rock-Paper-Scissors Duel) & /wordchain (Antakshari)."""
import asyncio
import contextlib
import html
import random
import re
import time
import uuid
from typing import Any, Dict

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS
from strings.helpers import to_small_caps

# ─────────────────────────────────────────────────────────────────────────────
# /rps — Solo vs Bot OR 2-Player Reply Duel
# ─────────────────────────────────────────────────────────────────────────────
_RPS_CHOICES = {"r": "🪨 ʀᴏᴄᴋ", "p": "📄 ᴘᴀᴘᴇʀ", "s": "✂️ ꜱᴄɪꜱꜱᴏʀꜱ"}
_RPS_BEATS = {"r": "s", "p": "r", "s": "p"}
_RPS_SESSIONS: Dict[str, Dict[str, Any]] = {}
_MAX_RPS_SESSIONS = 300
_RPS_TTL_SEC = 600


def _prune_rps() -> None:
    now = time.time()
    for k in list(_RPS_SESSIONS.keys()):
        if now - _RPS_SESSIONS[k].get("ts", 0) > _RPS_TTL_SEC:
            _RPS_SESSIONS.pop(k, None)
    while len(_RPS_SESSIONS) >= _MAX_RPS_SESSIONS:
        _RPS_SESSIONS.pop(next(iter(_RPS_SESSIONS)), None)


def _rps_kb(gid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🪨 ʀᴏᴄᴋ", callback_data=f"rps:{gid}:r"),
                InlineKeyboardButton("📄 ᴘᴀᴘᴇʀ", callback_data=f"rps:{gid}:p"),
                InlineKeyboardButton("✂️ ꜱᴄɪꜱꜱᴏʀꜱ", callback_data=f"rps:{gid}:s"),
            ],
            [InlineKeyboardButton("✖ ᴄᴀɴᴄᴇʟ", callback_data=f"rps:{gid}:x")],
        ]
    )


@app.on_message(filters.command(["rps"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_rps(_, message: Message):
    """Play Rock-Paper-Scissors vs Annie Bot, or reply to a friend for a 2P duel."""
    if not message.from_user:
        return
    _prune_rps()
    p1 = message.from_user
    replied = message.reply_to_message
    if replied and getattr(replied, "forum_topic_created", None):
        replied = None
    target = replied.from_user if replied and replied.from_user else None
    if target and (target.id == p1.id or target.is_bot):
        target = None

    gid = uuid.uuid4().hex[:8]
    _RPS_SESSIONS[gid] = {
        "p1": p1.id,
        "p1_name": p1.first_name or "Player 1",
        "p2": target.id if target else 0,
        "p2_name": (target.first_name or "Player 2") if target else "Annie Bot",
        "picks": {},
        "ts": time.time(),
    }

    if target:
        txt = (
            f"⚔️ <b>ʀᴏᴄᴋ · ᴘᴀᴘᴇʀ · ꜱᴄɪꜱꜱᴏʀꜱ ᴅᴜᴇʟ!</b>\n\n"
            f"👤 {p1.mention} ᴠꜱ {target.mention}\n"
            "ʙᴏᴛʜ ᴘʟᴀʏᴇʀꜱ ᴛᴀᴘ ʏᴏᴜʀ ꜱᴇᴄʀᴇᴛ ᴍᴏᴠᴇ ʙᴇʟᴏᴡ :"
        )
    else:
        txt = (
            f"🎮 <b>ʀᴏᴄᴋ · ᴘᴀᴘᴇʀ · ꜱᴄɪꜱꜱᴏʀꜱ</b>\n\n"
            f"👤 {p1.mention} ᴠꜱ 🤖 <b>ᴀɴɴɪᴇ ʙᴏᴛ</b>\n"
            "ᴛᴀᴘ ʏᴏᴜʀ ᴍᴏᴠᴇ ʙᴇʟᴏᴡ :"
        )
    await message.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=_rps_kb(gid))


@app.on_callback_query(filters.regex(r"^rps:") & ~BANNED_USERS)
@capture_callback_err
async def cb_rps(_, query: CallbackQuery):
    if not query.from_user or not query.data:
        return await query.answer()
    parts = query.data.split(":")
    if len(parts) != 3:
        return await query.answer()
    _, gid, pick = parts
    sess = _RPS_SESSIONS.get(gid)
    if not sess or (time.time() - float(sess.get("ts") or 0)) > _RPS_TTL_SEC:
        _RPS_SESSIONS.pop(gid, None)
        return await query.answer("⌛ ᴛʜɪꜱ ʀᴘꜱ ᴍᴀᴛᴄʜ ʜᴀꜱ ᴇxᴘɪʀᴇᴅ. ꜱᴛᴀʀᴛ ᴀɢᴀɪɴ ᴡɪᴛʜ /rps!", show_alert=True)

    uid = query.from_user.id
    p1, p2 = sess["p1"], sess["p2"]

    if pick == "x":
        if uid not in (p1, p2) and uid not in SUDOERS:
            return await query.answer("🚫 ᴏɴʟʏ ᴛʜᴇ ᴘʟᴀʏᴇʀꜱ ᴄᴀɴ ᴄᴀɴᴄᴇʟ ᴛʜɪꜱ ᴍᴀᴛᴄʜ.", show_alert=True)
        _RPS_SESSIONS.pop(gid, None)
        await query.answer("ᴄᴀɴᴄᴇʟʟᴇᴅ.")
        with contextlib.suppress(Exception):
            await query.edit_message_text("🚫 <b>ʀᴘꜱ ᴍᴀᴛᴄʜ ᴄᴀɴᴄᴇʟʟᴇᴅ.</b>", parse_mode=ParseMode.HTML)
        return

    if pick not in _RPS_CHOICES:
        return await query.answer()

    if p2 == 0:
        if uid != p1:
            return await query.answer("ᴛʜɪꜱ ᴍᴀᴛᴄʜ ʙᴇʟᴏɴɢꜱ ᴛᴏ ꜱᴏᴍᴇᴏɴᴇ ᴇʟꜱᴇ! ᴜꜱᴇ /rps.", show_alert=True)
        bot_pick = random.choice(["r", "p", "s"])
        p1_sc = html.escape(to_small_caps(sess["p1_name"], keep_commands=False))
        if pick == bot_pick:
            verdict = "🤝 <b>ᴅʀᴀᴡ!</b>"
        elif _RPS_BEATS[pick] == bot_pick:
            verdict = f"🏆 <b>{p1_sc} ᴡɪɴꜱ!</b>"
        else:
            verdict = "🤖 <b>ᴀɴɴɪᴇ ʙᴏᴛ ᴡɪɴꜱ!</b>"
        _RPS_SESSIONS.pop(gid, None)
        await query.answer()
        with contextlib.suppress(Exception):
            return await query.edit_message_text(
                f"🎮 <b>ʀᴏᴄᴋ · ᴘᴀᴘᴇʀ · ꜱᴄɪꜱꜱᴏʀꜱ ʀᴇꜱᴜʟᴛ</b>\n\n"
                f"• {p1_sc} : <b>{_RPS_CHOICES[pick]}</b>\n"
                f"• 🤖 ᴀɴɴɪᴇ ʙᴏᴛ : <b>{_RPS_CHOICES[bot_pick]}</b>\n\n"
                f"{verdict}",
                parse_mode=ParseMode.HTML,
            )
        return

    if uid not in (p1, p2):
        return await query.answer("🚫 ᴏɴʟʏ ᴛʜᴇ ᴛᴡᴏ ᴅᴜᴇʟɪꜱᴛꜱ ᴄᴀɴ ᴘʟᴀʏ!", show_alert=True)
    if uid in sess["picks"]:
        return await query.answer("🔒 ʏᴏᴜʀ ᴍᴏᴠᴇ ɪꜱ ᴀʟʀᴇᴀᴅʏ ʟᴏᴄᴋᴇᴅ ɪɴ!", show_alert=True)

    sess["picks"][uid] = pick
    await query.answer(f"🔒 ʟᴏᴄᴋᴇᴅ ɪɴ : {_RPS_CHOICES[pick]}", show_alert=False)

    if p1 in sess["picks"] and p2 in sess["picks"]:
        c1, c2 = sess["picks"][p1], sess["picks"][p2]
        n1 = html.escape(to_small_caps(sess["p1_name"], keep_commands=False))
        n2 = html.escape(to_small_caps(sess["p2_name"], keep_commands=False))
        if c1 == c2:
            verdict = "🤝 <b>ɪᴛ'ꜱ ᴀ ᴛɪᴇ!</b>"
        elif _RPS_BEATS[c1] == c2:
            verdict = f"🏆 <b>{n1} ᴡɪɴꜱ!</b>"
        else:
            verdict = f"🏆 <b>{n2} ᴡɪɴꜱ!</b>"
        _RPS_SESSIONS.pop(gid, None)
        with contextlib.suppress(Exception):
            await query.edit_message_text(
                f"⚔️ <b>ʀᴘꜱ ᴅᴜᴇʟ ʀᴇꜱᴜʟᴛ</b>\n\n"
                f"• {n1} : <b>{_RPS_CHOICES[c1]}</b>\n"
                f"• {n2} : <b>{_RPS_CHOICES[c2]}</b>\n\n"
                f"{verdict}",
                parse_mode=ParseMode.HTML,
            )
    else:
        waiting = to_small_caps(sess["p2_name"] if p1 in sess["picks"] else sess["p1_name"], keep_commands=False)
        with contextlib.suppress(Exception):
            await query.edit_message_text(
                f"⚔️ <b>ʀᴏᴄᴋ · ᴘᴀᴘᴇʀ · ꜱᴄɪꜱꜱᴏʀꜱ ᴅᴜᴇʟ!</b>\n\n"
                f"✅ ᴏɴᴇ ᴘʟᴀʏᴇʀ ʟᴏᴄᴋᴇᴅ ɪɴ. ᴡᴀɪᴛɪɴɢ ꜰᴏʀ <b>{html.escape(waiting)}</b>…",
                parse_mode=ParseMode.HTML,
                reply_markup=_rps_kb(gid),
            )


# ─────────────────────────────────────────────────────────────────────────────
# /wordchain — Group Antakshari / Word Chain with Live Countdown Timer
# ─────────────────────────────────────────────────────────────────────────────
_WC_WORD_RE = re.compile(r"^[a-zA-Z]{3,24}$")
_WC_TURN_TIMEOUT = 25
_WC_TIMER_STEP = 5
_WC_LOBBY_TTL = 300
_WC_BOT_VOCAB = (
    "apple", "aurora", "anchor", "artist", "bass", "beat", "blaze", "breeze",
    "chord", "cloud", "comet", "cosmos", "dance", "delta", "dream", "drift",
    "echo", "ember", "energy", "enigma", "flame", "flash", "focus", "fusion",
    "galaxy", "groove", "glow", "guitar", "harmony", "heart", "horizon", "hymn",
    "icon", "ignite", "indigo", "island", "jazz", "joker", "joy", "jungle",
    "karma", "kernel", "kingdom", "knight", "laser", "legend", "lyric", "lunar",
    "magic", "melody", "mirage", "music", "nebula", "neon", "nova", "night",
    "oasis", "ocean", "orbit", "ozone", "pearl", "piano", "pixel", "pulse",
    "quantum", "quest", "quiver", "rhythm", "river", "rocket", "ruby", "shadow",
    "signal", "sonic", "spark", "tempo", "thunder", "tiger", "turbo", "ultra",
    "unicorn", "utopia", "velvet", "vibe", "victory", "vinyl", "wave", "whisper",
    "wizard", "wonder", "xenon", "xylo", "yacht", "yearn", "youth", "zenith",
    "zephyr", "zodiac", "zone",
)
_WC_GAMES: Dict[int, Dict[str, Any]] = {}
_WC_LOCKS: Dict[int, asyncio.Lock] = {}


def _wc_lock(chat_id: int) -> asyncio.Lock:
    lk = _WC_LOCKS.get(chat_id)
    if lk is None:
        if len(_WC_LOCKS) > 512:
            for k in list(_WC_LOCKS.keys())[:128]:
                if k not in _WC_GAMES and not _WC_LOCKS[k].locked():
                    _WC_LOCKS.pop(k, None)
        lk = asyncio.Lock()
        _WC_LOCKS[chat_id] = lk
    return lk


def _wc_kb(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✋ ᴊᴏɪɴ", callback_data=f"wc:join:{chat_id}"),
                InlineKeyboardButton("▶ ꜱᴛᴀʀᴛ", callback_data=f"wc:start:{chat_id}"),
                InlineKeyboardButton("✖ ᴄᴀɴᴄᴇʟ", callback_data=f"wc:cancel:{chat_id}"),
            ]
        ]
    )


def _wc_timer_bar(remaining: int, total: int = _WC_TURN_TIMEOUT) -> str:
    blocks = 8
    filled = max(0, min(blocks, round((remaining / max(1, total)) * blocks)))
    return "▰" * filled + "▱" * (blocks - filled)


def _wc_turn_text(player_name: str, next_char: str, remaining: int, rounds: int = 0) -> str:
    sc_name = html.escape(to_small_caps(player_name, keep_commands=False))
    req = next_char.upper()
    bar = _wc_timer_bar(remaining)
    return (
        f"🎯 <b>{sc_name}'ꜱ ᴛᴜʀɴ</b>  ·  ⏱️ <code>{remaining}s</code> [{bar}]\n"
        f"• ᴛʏᴘᴇ ᴀɴʏ ᴇɴɢʟɪꜱʜ ᴡᴏʀᴅ (3+ ʟᴇᴛᴛᴇʀꜱ) ꜱᴛᴀʀᴛɪɴɢ ᴡɪᴛʜ <b><code>{req}</code></b>!\n"
        f"• <b>ᴡᴏʀᴅꜱ ᴘʟᴀʏᴇᴅ :</b> <code>{rounds}</code>"
    )


def _cancel_wc_tasks(g: Dict[str, Any]) -> None:
    for key in ("timer_task", "lobby_task"):
        t = g.get(key)
        if t and not t.done():
            t.cancel()


async def _wc_lobby_watchdog(chat_id: int, lobby_msg: Message | None) -> None:
    try:
        await asyncio.sleep(_WC_LOBBY_TTL)
    except asyncio.CancelledError:
        return
    async with _wc_lock(chat_id):
        g = _WC_GAMES.get(chat_id)
        if not g or g.get("status") != "lobby":
            return
        _WC_GAMES.pop(chat_id, None)
    if lobby_msg:
        with contextlib.suppress(Exception):
            await lobby_msg.edit_text("⌛ <b>ᴡᴏʀᴅ ᴄʜᴀɪɴ ʟᴏʙʙʏ ᴇxᴘɪʀᴇᴅ.</b>", parse_mode=ParseMode.HTML)


async def _wc_turn_watchdog(chat_id: int, gen: int, turn_msg: Message | None, player_name: str, next_char: str, rounds: int) -> None:
    remaining = _WC_TURN_TIMEOUT
    try:
        while remaining > 0:
            step = min(_WC_TIMER_STEP, remaining)
            await asyncio.sleep(step)
            remaining -= step
            g = _WC_GAMES.get(chat_id)
            if not g or g.get("status") != "running" or g.get("gen") != gen:
                return
            if remaining > 0 and turn_msg:
                with contextlib.suppress(Exception):
                    await turn_msg.edit_text(
                        _wc_turn_text(player_name, next_char, remaining, rounds),
                        parse_mode=ParseMode.HTML,
                    )
    except asyncio.CancelledError:
        return

    async with _wc_lock(chat_id):
        g = _WC_GAMES.get(chat_id)
        if not g or g.get("status") != "running" or g.get("gen") != gen:
            return
        g["gen"] += 1
        players = g["players"]
        if not players:
            _WC_GAMES.pop(chat_id, None)
            return
        if g["turn_idx"] >= len(players):
            g["turn_idx"] = 0
        elim = players.pop(g["turn_idx"])
        if g["turn_idx"] >= len(players) and players:
            g["turn_idx"] = 0
        total_rounds = g["rounds"]
        vs_bot = g["vs_bot"]
        winner_after = (players[0] if len(players) == 1 and not vs_bot else None)
        should_end = (len(players) <= 1 and not vs_bot) or (vs_bot and not players)
        if should_end:
            _WC_GAMES.pop(chat_id, None)

    if turn_msg:
        with contextlib.suppress(Exception):
            await turn_msg.edit_text(
                _wc_turn_text(player_name, next_char, 0, rounds),
                parse_mode=ParseMode.HTML,
            )
    elim_sc = html.escape(to_small_caps(elim["name"], keep_commands=False))
    with contextlib.suppress(Exception):
        await app.send_message(
            chat_id,
            f"⏰ <b>ᴛɪᴍᴇ'ꜱ ᴜᴘ!</b> {elim_sc} ᴡᴀꜱ ᴇʟɪᴍɪɴᴀᴛᴇᴅ!",
            parse_mode=ParseMode.HTML,
        )

    if should_end:
        if winner_after:
            w_sc = html.escape(to_small_caps(winner_after["name"], keep_commands=False))
            with contextlib.suppress(Exception):
                await app.send_message(
                    chat_id,
                    f"🏆 <b>ᴡᴏʀᴅ ᴄʜᴀɪɴ ᴡɪɴɴᴇʀ :</b> {w_sc} (<code>{total_rounds}</code> ᴡᴏʀᴅꜱ)!",
                    parse_mode=ParseMode.HTML,
                )
        elif vs_bot:
            with contextlib.suppress(Exception):
                await app.send_message(
                    chat_id,
                    f"🤖 <b>ᴀɴɴɪᴇ ʙᴏᴛ ᴡɪɴꜱ ᴡᴏʀᴅ ᴄʜᴀɪɴ!</b> ᴛᴏᴛᴀʟ ᴡᴏʀᴅꜱ : <code>{total_rounds}</code>",
                    parse_mode=ParseMode.HTML,
                )
        return

    await _wc_prompt_turn(chat_id, g)


async def _wc_prompt_turn(chat_id: int, g: Dict[str, Any]) -> None:
    cur_t = g.get("timer_task")
    if cur_t and cur_t is not asyncio.current_task() and not cur_t.done():
        cur_t.cancel()
    g["timer_task"] = None
    g["gen"] += 1
    gen = g["gen"]
    players = g["players"]
    if not players:
        _WC_GAMES.pop(chat_id, None)
        return
    if g["turn_idx"] >= len(players):
        g["turn_idx"] = 0
    cur = players[g["turn_idx"]]
    next_char = g["next_char"]
    rounds = g["rounds"]
    turn_msg = None
    with contextlib.suppress(Exception):
        turn_msg = await app.send_message(
            chat_id,
            _wc_turn_text(cur["name"], next_char, _WC_TURN_TIMEOUT, rounds),
            parse_mode=ParseMode.HTML,
        )
    if _WC_GAMES.get(chat_id) is g and g.get("status") == "running" and g.get("gen") == gen:
        g["timer_task"] = spawn_task(
            _wc_turn_watchdog(chat_id, gen, turn_msg, cur["name"], next_char, rounds),
            name=f"wc_turn_{chat_id}",
        )


async def _wc_start_match(chat_id: int) -> None:
    async with _wc_lock(chat_id):
        g = _WC_GAMES.get(chat_id)
        if not g or g["status"] not in ("lobby", "starting"):
            return
        if g.get("lobby_task") and not g["lobby_task"].done():
            g["lobby_task"].cancel()
        if not g["players"]:
            _WC_GAMES.pop(chat_id, None)
            return
        g["status"] = "running"
        g["vs_bot"] = len(g["players"]) == 1
        first_word = random.choice(["music", "velvet", "aurora", "harmony", "rhythm"])
        g["used"].add(first_word)
        g["last_word"] = first_word
        g["next_char"] = first_word[-1]
        g["turn_idx"] = 0
        mode_lbl = "ꜱᴏʟᴏ ᴠꜱ 🤖 ᴀɴɴɪᴇ ʙᴏᴛ" if g["vs_bot"] else f"<code>{len(g['players'])}</code> ᴘʟᴀʏᴇʀꜱ"

    with contextlib.suppress(Exception):
        await app.send_message(
            chat_id,
            f"🔤 <b>ᴡᴏʀᴅ ᴄʜᴀɪɴ ꜱᴛᴀʀᴛᴇᴅ ({mode_lbl})!</b>\n"
            f"• ꜱᴛᴀʀᴛɪɴɢ ᴡᴏʀᴅ : <b><code>{first_word.upper()}</code></b>\n"
            "• ᴜꜱᴇ <code>/stopwordchain</code> ᴀɴʏᴛɪᴍᴇ ᴛᴏ ᴇɴᴅ.",
            parse_mode=ParseMode.HTML,
        )
    await _wc_prompt_turn(chat_id, g)


def _prune_stale_wc() -> None:
    now = time.time()
    for cid in list(_WC_GAMES.keys()):
        st = _WC_GAMES[cid]
        if st.get("status") == "lobby" and (now - st.get("ts", 0)) > _WC_LOBBY_TTL:
            _cancel_wc_tasks(st)
            _WC_GAMES.pop(cid, None)


@app.on_message(filters.command(["wordchain", "antakshari"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_wordchain(_, message: Message):
    """Start a Word Chain / Antakshari lobby in the group."""
    if not message.from_user:
        return
    _prune_stale_wc()
    chat_id = message.chat.id
    if chat_id in _WC_GAMES:
        return await message.reply_text(
            "⚠️ <b>ᴀ ᴡᴏʀᴅ ᴄʜᴀɪɴ ɢᴀᴍᴇ ɪꜱ ᴀʟʀᴇᴀᴅʏ ᴀᴄᴛɪᴠᴇ ʜᴇʀᴇ!</b>\n• ᴜꜱᴇ <code>/stopwordchain</code> ꜰɪʀꜱᴛ.",
            parse_mode=ParseMode.HTML,
        )
    if len(_WC_GAMES) > 200:
        return await message.reply_text("⚠️ <b>ʙᴜꜱʏ ʀɪɢʜᴛ ɴᴏᴡ. ᴛʀʏ ᴀɢᴀɪɴ ɪɴ ᴀ ᴍᴏᴍᴇɴᴛ.</b>", parse_mode=ParseMode.HTML)

    host_name = to_small_caps(message.from_user.first_name or "Player 1", keep_commands=False)
    g: Dict[str, Any] = {
        "status": "lobby",
        "host": message.from_user.id,
        "players": [{"id": message.from_user.id, "name": message.from_user.first_name or "Player 1"}],
        "used": set(),
        "last_word": "",
        "next_char": "",
        "turn_idx": 0,
        "rounds": 0,
        "vs_bot": False,
        "gen": 0,
        "ts": time.time(),
        "timer_task": None,
        "lobby_task": None,
    }
    _WC_GAMES[chat_id] = g
    lobby_msg = await message.reply_text(
        "🔤 <b>ᴡᴏʀᴅ ᴄʜᴀɪɴ ʟᴏʙʙʏ ᴏᴘᴇɴᴇᴅ!</b>\n\n"
        f"• <b>ᴘʟᴀʏᴇʀꜱ (1) :</b> {html.escape(host_name)}\n"
        f"• <b>ᴛᴜʀɴ ᴛɪᴍᴇʀ :</b> <code>{_WC_TURN_TIMEOUT}s</code> ʟɪᴠᴇ ᴄᴏᴜɴᴛᴅᴏᴡɴ\n"
        "ᴛᴀᴘ <b>✋ ᴊᴏɪɴ</b> ᴛᴏ ᴇɴᴛᴇʀ, ᴏʀ <b>▶ ꜱᴛᴀʀᴛ</b>!",
        parse_mode=ParseMode.HTML,
        reply_markup=_wc_kb(chat_id),
    )
    g["lobby_task"] = spawn_task(_wc_lobby_watchdog(chat_id, lobby_msg), name=f"wc_lobby_{chat_id}")


@app.on_message(filters.command(["stopwordchain"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_stop_wordchain(_, message: Message):
    chat_id = message.chat.id
    g = _WC_GAMES.get(chat_id)
    if not g:
        return await message.reply_text("ℹ️ <b>ɴᴏ ᴀᴄᴛɪᴠᴇ ᴡᴏʀᴅ ᴄʜᴀɪɴ ɢᴀᴍᴇ ɪɴ ᴛʜɪꜱ ᴄʜᴀᴛ.</b>", parse_mode=ParseMode.HTML)
    uid = message.from_user.id if message.from_user else 0
    allowed = uid == g["host"] or uid in SUDOERS
    if not allowed and uid:
        with contextlib.suppress(Exception):
            m = await app.get_chat_member(chat_id, uid)
            allowed = m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
    if not allowed:
        return await message.reply_text("❌ <b>ᴏɴʟʏ ᴛʜᴇ ʜᴏꜱᴛ ᴏʀ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ꜱᴛᴏᴘ ᴛʜᴇ ɢᴀᴍᴇ.</b>", parse_mode=ParseMode.HTML)

    async with _wc_lock(chat_id):
        g["gen"] += 1
        _cancel_wc_tasks(g)
        rounds = g["rounds"]
        _WC_GAMES.pop(chat_id, None)
    await message.reply_text(
        f"🛑 <b>ᴡᴏʀᴅ ᴄʜᴀɪɴ ꜱᴛᴏᴘᴘᴇᴅ</b> ᴀꜰᴛᴇʀ <code>{rounds}</code> ᴡᴏʀᴅꜱ.",
        parse_mode=ParseMode.HTML,
    )


@app.on_callback_query(filters.regex(r"^wc:") & ~BANNED_USERS)
@capture_callback_err
async def cb_wordchain(_, query: CallbackQuery):
    if not query.from_user or not query.data:
        return await query.answer()
    parts = query.data.split(":")
    if len(parts) != 3:
        return await query.answer()
    _, action, cid_str = parts
    try:
        chat_id = int(cid_str)
    except ValueError:
        return await query.answer()

    g = _WC_GAMES.get(chat_id)
    if not g or g["status"] != "lobby":
        return await query.answer("⌛ ʟᴏʙʙʏ ᴀʟʀᴇᴀᴅʏ ꜱᴛᴀʀᴛᴇᴅ ᴏʀ ᴄʟᴏꜱᴇᴅ.", show_alert=True)

    uid = query.from_user.id
    if action == "join":
        if any(p["id"] == uid for p in g["players"]):
            return await query.answer("ʏᴏᴜ ᴀʟʀᴇᴀᴅʏ ᴊᴏɪɴᴇᴅ!")
        if len(g["players"]) >= 12:
            return await query.answer("ʟᴏʙʙʏ ɪꜱ ꜰᴜʟʟ (12 ᴍᴀx).", show_alert=True)
        g["players"].append({"id": uid, "name": query.from_user.first_name or f"Player {len(g['players'])+1}"})
        names = ", ".join(html.escape(to_small_caps(p["name"], keep_commands=False)) for p in g["players"])
        await query.answer("✅ ᴊᴏɪɴᴇᴅ ᴡᴏʀᴅ ᴄʜᴀɪɴ!")
        with contextlib.suppress(Exception):
            await query.edit_message_text(
                f"🔤 <b>ᴡᴏʀᴅ ᴄʜᴀɪɴ ʟᴏʙʙʏ ({len(g['players'])} ᴘʟᴀʏᴇʀꜱ)</b>\n\n• {names}\n"
                "ᴛᴀᴘ <b>▶ ꜱᴛᴀʀᴛ</b> ᴡʜᴇɴ ʀᴇᴀᴅʏ!",
                parse_mode=ParseMode.HTML,
                reply_markup=_wc_kb(chat_id),
            )
    elif action == "start":
        if uid != g["host"] and uid not in SUDOERS:
            return await query.answer("🚫 ᴏɴʟʏ ᴛʜᴇ ʜᴏꜱᴛ ᴄᴀɴ ꜱᴛᴀʀᴛ ᴇᴀʀʟʏ.", show_alert=True)
        g["status"] = "starting"
        await query.answer("▶ ꜱᴛᴀʀᴛɪɴɢ!")
        with contextlib.suppress(Exception):
            await query.message.delete()
        await _wc_start_match(chat_id)
    elif action == "cancel":
        if uid != g["host"] and uid not in SUDOERS:
            return await query.answer("🚫 ᴏɴʟʏ ᴛʜᴇ ʜᴏꜱᴛ ᴄᴀɴ ᴄᴀɴᴄᴇʟ.", show_alert=True)
        async with _wc_lock(chat_id):
            _cancel_wc_tasks(g)
            _WC_GAMES.pop(chat_id, None)
        await query.answer("ᴄᴀɴᴄᴇʟʟᴇᴅ.")
        with contextlib.suppress(Exception):
            await query.edit_message_text("🚫 <b>ᴡᴏʀᴅ ᴄʜᴀɪɴ ʟᴏʙʙʏ ᴄᴀɴᴄᴇʟʟᴇᴅ.</b>", parse_mode=ParseMode.HTML)


@app.on_message(filters.group & filters.text & ~BANNED_USERS, group=9)
@capture_err
async def watch_wordchain(_, message: Message):
    if not message.from_user or not message.text:
        return
    chat_id = message.chat.id
    g = _WC_GAMES.get(chat_id)
    if not g or g["status"] != "running":
        return
    if message.text.startswith("/"):
        return

    word = message.text.strip().split()[0].lower()
    if not _WC_WORD_RE.match(word):
        return

    async with _wc_lock(chat_id):
        g = _WC_GAMES.get(chat_id)
        if not g or g.get("status") != "running":
            return
        players = g["players"]
        if not players:
            _WC_GAMES.pop(chat_id, None)
            return
        if g["turn_idx"] >= len(players):
            g["turn_idx"] = 0
        cur = players[g["turn_idx"]]
        if message.from_user.id != cur["id"]:
            return
        if word[0] != g["next_char"]:
            req_c = g["next_char"].upper()
            err_mode = "wrong_char"
        elif word in g["used"]:
            err_mode = "used"
            req_c = ""
        else:
            err_mode = ""
            req_c = ""
            # Cancel watchdog & advance gen BEFORE releasing lock / awaiting Telegram I/O
            if g.get("timer_task") and not g["timer_task"].done():
                g["timer_task"].cancel()
            g["gen"] += 1
            gen_snapshot = g["gen"]
            g["used"].add(word)
            g["last_word"] = word
            g["next_char"] = word[-1]
            g["rounds"] += 1
            bot_word = ""
            bot_beat = False
            if g["vs_bot"]:
                cands = [w for w in _WC_BOT_VOCAB if w.startswith(g["next_char"]) and w not in g["used"]]
                if not cands:
                    bot_beat = True
                    rounds_total = g["rounds"]
                    _WC_GAMES.pop(chat_id, None)
                else:
                    bot_word = random.choice(cands)
                    g["used"].add(bot_word)
                    g["last_word"] = bot_word
                    g["next_char"] = bot_word[-1]
                    g["rounds"] += 1
            else:
                g["turn_idx"] = (g["turn_idx"] + 1) % len(g["players"])

    if err_mode == "wrong_char":
        return await message.reply_text(
            f"❌ <b>ᴡᴏʀᴅ ᴍᴜꜱᴛ ꜱᴛᴀʀᴛ ᴡɪᴛʜ</b> <b><code>{req_c}</code></b>!",
            parse_mode=ParseMode.HTML,
        )
    if err_mode == "used":
        return await message.reply_text(
            f"⚠️ <b><code>{word.upper()}</code></b> ᴡᴀꜱ ᴀʟʀᴇᴀᴅʏ ᴜꜱᴇᴅ! ᴛʀʏ ᴀɴᴏᴛʜᴇʀ.",
            parse_mode=ParseMode.HTML,
        )
    if bot_beat:
        c_sc = html.escape(to_small_caps(cur["name"], keep_commands=False))
        return await message.reply_text(
            f"🏆 <b>{c_sc} ʙᴇᴀᴛ ᴀɴɴɪᴇ ʙᴏᴛ!</b> ᴛᴏᴛᴀʟ ᴡᴏʀᴅꜱ : <code>{rounds_total}</code>!",
            parse_mode=ParseMode.HTML,
        )
    if bot_word:
        await message.reply_text(
            f"✅ <code>{word.upper()}</code> → 🤖 <b><code>{bot_word.upper()}</code></b>",
            parse_mode=ParseMode.HTML,
        )

    if _WC_GAMES.get(chat_id) is g and g.get("gen") == gen_snapshot:
        await _wc_prompt_turn(chat_id, g)
