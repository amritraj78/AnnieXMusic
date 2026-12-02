# Authored By Certified Coders © 2025
"""Group chat multiplayer games: /rps (Rock-Paper-Scissors Duel) & /wordchain (Antakshari)."""
import asyncio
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
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

# ─────────────────────────────────────────────────────────────────────────────
# /rps — Solo vs Bot OR 2-Player Reply Duel
# ─────────────────────────────────────────────────────────────────────────────
_RPS_CHOICES = {"r": "🪨 Rock", "p": "📄 Paper", "s": "✂️ Scissors"}
_RPS_BEATS = {"r": "s", "p": "r", "s": "p"}
_RPS_SESSIONS: Dict[str, Dict[str, Any]] = {}
_MAX_RPS_SESSIONS = 300


def _prune_rps() -> None:
    if len(_RPS_SESSIONS) < _MAX_RPS_SESSIONS:
        return
    now = time.time()
    for k in list(_RPS_SESSIONS.keys()):
        if now - _RPS_SESSIONS[k].get("ts", 0) > 600:
            _RPS_SESSIONS.pop(k, None)
    while len(_RPS_SESSIONS) >= _MAX_RPS_SESSIONS:
        _RPS_SESSIONS.pop(next(iter(_RPS_SESSIONS)))


def _rps_kb(gid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🪨 Rock", callback_data=f"rps:{gid}:r"),
                InlineKeyboardButton("📄 Paper", callback_data=f"rps:{gid}:p"),
                InlineKeyboardButton("✂️ Scissors", callback_data=f"rps:{gid}:s"),
            ]
        ]
    )


@app.on_message(filters.command(["rps"]) & ~BANNED_USERS)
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
            f"⚔️ <b>Rock · Paper · Scissors Duel!</b>\n\n"
            f"👤 {p1.mention} vs {target.mention}\n"
            "Both players tap your secret move below:"
        )
    else:
        txt = (
            f"🎮 <b>Rock · Paper · Scissors</b>\n\n"
            f"👤 {p1.mention} vs 🤖 <b>Annie Bot</b>\n"
            "Tap your move below:"
        )
    await message.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=_rps_kb(gid))


@app.on_callback_query(filters.regex(r"^rps:") & ~BANNED_USERS)
@capture_err
async def cb_rps(_, query: CallbackQuery):
    if not query.from_user or not query.data:
        return await query.answer()
    parts = query.data.split(":")
    if len(parts) != 3:
        return await query.answer()
    _, gid, pick = parts
    if pick not in _RPS_CHOICES:
        return await query.answer()
    sess = _RPS_SESSIONS.get(gid)
    if not sess:
        return await query.answer("⌛ This RPS match has expired. Start a new one with /rps!", show_alert=True)

    uid = query.from_user.id
    p1, p2 = sess["p1"], sess["p2"]

    if p2 == 0:
        if uid != p1:
            return await query.answer("This match belongs to someone else! Use /rps to start yours.", show_alert=True)
        bot_pick = random.choice(["r", "p", "s"])
        if pick == bot_pick:
            verdict = "🤝 <b>Draw!</b>"
        elif _RPS_BEATS[pick] == bot_pick:
            verdict = f"🏆 <b>{html.escape(sess['p1_name'])} Wins!</b>"
        else:
            verdict = "🤖 <b>Annie Bot Wins!</b>"
        _RPS_SESSIONS.pop(gid, None)
        await query.answer()
        try:
            return await query.edit_message_text(
                f"🎮 <b>Rock · Paper · Scissors Result</b>\n\n"
                f"• {html.escape(sess['p1_name'])}: <b>{_RPS_CHOICES[pick]}</b>\n"
                f"• 🤖 Annie Bot: <b>{_RPS_CHOICES[bot_pick]}</b>\n\n"
                f"{verdict}",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            return

    if uid not in (p1, p2):
        return await query.answer("Only the two duelists can play this match!", show_alert=True)

    sess["picks"][uid] = pick
    await query.answer(f"Locked in: {_RPS_CHOICES[pick]}!", show_alert=False)

    if p1 in sess["picks"] and p2 in sess["picks"]:
        c1, c2 = sess["picks"][p1], sess["picks"][p2]
        n1, n2 = html.escape(sess["p1_name"]), html.escape(sess["p2_name"])
        if c1 == c2:
            verdict = "🤝 <b>It's a Tie!</b>"
        elif _RPS_BEATS[c1] == c2:
            verdict = f"🏆 <b>{n1} Wins!</b>"
        else:
            verdict = f"🏆 <b>{n2} Wins!</b>"
        _RPS_SESSIONS.pop(gid, None)
        try:
            await query.edit_message_text(
                f"⚔️ <b>RPS Duel Result</b>\n\n"
                f"• {n1}: <b>{_RPS_CHOICES[c1]}</b>\n"
                f"• {n2}: <b>{_RPS_CHOICES[c2]}</b>\n\n"
                f"{verdict}",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
    else:
        waiting = sess["p2_name"] if p1 in sess["picks"] else sess["p1_name"]
        try:
            await query.edit_message_text(
                f"⚔️ <b>Rock · Paper · Scissors Duel!</b>\n\n"
                f"✅ One player locked in. Waiting for <b>{html.escape(waiting)}</b>…",
                parse_mode=ParseMode.HTML,
                reply_markup=_rps_kb(gid),
            )
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# /wordchain — Group Antakshari / Word Chain
# ─────────────────────────────────────────────────────────────────────────────
_WC_WORD_RE = re.compile(r"^[a-zA-Z]{3,24}$")
_WC_TURN_TIMEOUT = 25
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


def _wc_kb(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✋ Join Game", callback_data=f"wc:join:{chat_id}"),
                InlineKeyboardButton("▶ Start Now", callback_data=f"wc:start:{chat_id}"),
            ],
            [InlineKeyboardButton("❌ Cancel", callback_data=f"wc:cancel:{chat_id}")],
        ]
    )


async def _wc_turn_watchdog(chat_id: int, gen: int) -> None:
    try:
        await asyncio.sleep(_WC_TURN_TIMEOUT)
    except asyncio.CancelledError:
        return
    g = _WC_GAMES.get(chat_id)
    if not g or g["status"] != "running" or g["gen"] != gen:
        return

    players = g["players"]
    if not players:
        _WC_GAMES.pop(chat_id, None)
        return
    if g["turn_idx"] >= len(players):
        g["turn_idx"] = 0
    elim = players.pop(g["turn_idx"])
    try:
        await app.send_message(
            chat_id,
            f"⏰ <b>Time's Up!</b> {html.escape(elim['name'])} was eliminated!",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass

    if len(players) <= 1 and not g["vs_bot"]:
        _WC_GAMES.pop(chat_id, None)
        if players:
            w = players[0]
            try:
                await app.send_message(
                    chat_id,
                    f"🏆 <b>Word Chain Winner:</b> {html.escape(w['name'])} (Score: <code>{g['rounds']}</code> words)!",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass
        return

    if g["vs_bot"] and not players:
        _WC_GAMES.pop(chat_id, None)
        try:
            await app.send_message(
                chat_id,
                f"🤖 <b>Annie Bot Wins Word Chain!</b> Total words: <code>{g['rounds']}</code>",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
        return

    if g["turn_idx"] >= len(players):
        g["turn_idx"] = 0
    await _wc_prompt_turn(chat_id, g)


async def _wc_prompt_turn(chat_id: int, g: Dict[str, Any]) -> None:
    if g["timer_task"] and not g["timer_task"].done():
        g["timer_task"].cancel()
    g["gen"] += 1
    gen = g["gen"]
    players = g["players"]
    if not players:
        _WC_GAMES.pop(chat_id, None)
        return
    if g["turn_idx"] >= len(players):
        g["turn_idx"] = 0
    cur = players[g["turn_idx"]]
    req = g["next_char"].upper()
    try:
        await app.send_message(
            chat_id,
            f"🎯 <b>{html.escape(cur['name'])}'s Turn</b> ({_WC_TURN_TIMEOUT}s)\n"
            f"Type any English word (3+ letters) starting with <b><code>{req}</code></b>!",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass
    if _WC_GAMES.get(chat_id) is g and g["status"] == "running" and g["gen"] == gen:
        g["timer_task"] = spawn_task(_wc_turn_watchdog(chat_id, gen), name=f"wc_turn_{chat_id}")


async def _wc_start_match(chat_id: int) -> None:
    g = _WC_GAMES.get(chat_id)
    if not g or g["status"] not in ("lobby", "starting"):
        return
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
    mode_lbl = "Solo vs 🤖 Annie Bot" if g["vs_bot"] else f"{len(g['players'])} Players"
    try:
        await app.send_message(
            chat_id,
            f"🔤 <b>Word Chain Started ({mode_lbl})!</b>\n"
            f"Starting word: <b><code>{first_word.upper()}</code></b>\n"
            "Use <code>/stopwordchain</code> anytime to end.",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass
    await _wc_prompt_turn(chat_id, g)


_WC_LOBBY_TTL = 300


def _prune_stale_wc() -> None:
    now = time.time()
    for cid in list(_WC_GAMES.keys()):
        st = _WC_GAMES[cid]
        if st.get("status") == "lobby" and (now - st.get("ts", 0)) > _WC_LOBBY_TTL:
            task = st.get("timer_task")
            if task and not task.done():
                task.cancel()
            _WC_GAMES.pop(cid, None)


@app.on_message(filters.command(["wordchain", "antakshari"]) & filters.group & ~BANNED_USERS)
@capture_err
async def cmd_wordchain(_, message: Message):
    """Start a Word Chain / Antakshari lobby in the group."""
    if not message.from_user:
        return
    _prune_stale_wc()
    chat_id = message.chat.id
    if chat_id in _WC_GAMES:
        return await message.reply_text(
            "⚠️ A Word Chain game is already active here! Use <code>/stopwordchain</code> first.",
            parse_mode=ParseMode.HTML,
        )
    if len(_WC_GAMES) > 200:
        return await message.reply_text("⚠️ Busy right now. Try again in a moment.")

    _WC_GAMES[chat_id] = {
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
    }
    await message.reply_text(
        "🔤 <b>Word Chain Lobby Opened!</b>\n\n"
        f"• Players (1): {html.escape(message.from_user.first_name or 'Player 1')}\n"
        "Tap <b>✋ Join Game</b> to enter, or <b>▶ Start Now</b>!",
        parse_mode=ParseMode.HTML,
        reply_markup=_wc_kb(chat_id),
    )


@app.on_message(filters.command(["stopwordchain"]) & filters.group & ~BANNED_USERS)
@capture_err
async def cmd_stop_wordchain(_, message: Message):
    chat_id = message.chat.id
    g = _WC_GAMES.get(chat_id)
    if not g:
        return await message.reply_text("No active Word Chain game in this chat.")
    uid = message.from_user.id if message.from_user else 0
    allowed = uid == g["host"] or uid in SUDOERS
    if not allowed and uid:
        try:
            m = await app.get_chat_member(chat_id, uid)
            allowed = m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
        except Exception:
            pass
    if not allowed:
        return await message.reply_text("❌ Only the host or group admins can stop the game.")

    if g["timer_task"] and not g["timer_task"].done():
        g["timer_task"].cancel()
    _WC_GAMES.pop(chat_id, None)
    await message.reply_text(
        f"🛑 <b>Word Chain Stopped</b> after <code>{g['rounds']}</code> words.",
        parse_mode=ParseMode.HTML,
    )


@app.on_callback_query(filters.regex(r"^wc:") & ~BANNED_USERS)
@capture_err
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
        return await query.answer("Lobby already started or closed.", show_alert=True)

    uid = query.from_user.id
    if action == "join":
        if any(p["id"] == uid for p in g["players"]):
            return await query.answer("You already joined!")
        if len(g["players"]) >= 12:
            return await query.answer("Lobby is full (12 max).", show_alert=True)
        g["players"].append({"id": uid, "name": query.from_user.first_name or f"Player {len(g['players'])+1}"})
        names = ", ".join(html.escape(p["name"]) for p in g["players"])
        await query.answer("Joined Word Chain!")
        try:
            await query.edit_message_text(
                f"🔤 <b>Word Chain Lobby ({len(g['players'])} Players)</b>\n\n• {names}\nTap <b>▶ Start Now</b> when ready!",
                parse_mode=ParseMode.HTML,
                reply_markup=_wc_kb(chat_id),
            )
        except Exception:
            pass
    elif action == "start":
        if uid != g["host"] and uid not in SUDOERS:
            return await query.answer("Only the host can start early.", show_alert=True)
        g["status"] = "starting"
        await query.answer("Starting!")
        try:
            await query.message.delete()
        except Exception:
            pass
        await _wc_start_match(chat_id)
    elif action == "cancel":
        if uid != g["host"] and uid not in SUDOERS:
            return await query.answer("Only the host can cancel.", show_alert=True)
        if g["timer_task"] and not g["timer_task"].done():
            g["timer_task"].cancel()
        _WC_GAMES.pop(chat_id, None)
        await query.answer("Cancelled.")
        try:
            await query.edit_message_text("🚫 Word Chain lobby cancelled.")
        except Exception:
            pass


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

    players = g["players"]
    if not players:
        _WC_GAMES.pop(chat_id, None)
        return
    if g["turn_idx"] >= len(players):
        g["turn_idx"] = 0
    cur = players[g["turn_idx"]]
    if message.from_user.id != cur["id"]:
        return

    word = message.text.strip().split()[0].lower()
    if not _WC_WORD_RE.match(word):
        return
    if word[0] != g["next_char"]:
        return await message.reply_text(
            f"❌ Word must start with <b><code>{g['next_char'].upper()}</code></b>!",
            parse_mode=ParseMode.HTML,
        )
    if word in g["used"]:
        return await message.reply_text(
            f"⚠️ <b><code>{word.upper()}</code></b> was already used! Try another.",
            parse_mode=ParseMode.HTML,
        )

    g["used"].add(word)
    g["last_word"] = word
    g["next_char"] = word[-1]
    g["rounds"] += 1

    if g["vs_bot"]:
        cands = [w for w in _WC_BOT_VOCAB if w.startswith(g["next_char"]) and w not in g["used"]]
        if not cands:
            if g["timer_task"] and not g["timer_task"].done():
                g["timer_task"].cancel()
            _WC_GAMES.pop(chat_id, None)
            return await message.reply_text(
                f"🏆 <b>{html.escape(cur['name'])} Beat Annie Bot!</b> Total words: <code>{g['rounds']}</code>!",
                parse_mode=ParseMode.HTML,
            )
        bot_word = random.choice(cands)
        g["used"].add(bot_word)
        g["last_word"] = bot_word
        g["next_char"] = bot_word[-1]
        g["rounds"] += 1
        await message.reply_text(
            f"✅ <code>{word.upper()}</code> → 🤖 <b><code>{bot_word.upper()}</code></b>",
            parse_mode=ParseMode.HTML,
        )
    else:
        g["turn_idx"] = (g["turn_idx"] + 1) % len(g["players"])

    await _wc_prompt_turn(chat_id, g)
