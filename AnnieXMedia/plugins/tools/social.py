# Authored By Certified Coders © 2025
"""Social & Trivia Plugins: /twin (compatibility), /lyricquiz, and /djboard."""
import asyncio
import contextlib
import hashlib
import html
import random
import re
import time
from typing import Any, Dict, List

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.charts import (
    arcade_profilesdb,
    group_chartsdb,
    update_arcade_profile,
    user_statsdb,
)
from AnnieXMedia.core.lyrics_utils import fetch_lyrics_data
from AnnieXMedia.core.party_sync import rare_title_for_xp, schedule_quest_action
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.core.track_cache import track_cachedb
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS

_ACTIVE_LYRIC_QUIZ: Dict[int, Dict[str, Any]] = {}
_LYRIC_SEED_SONGS = [
    "Tum Hi Ho Arijit Singh",
    "Kesariya Brahmastra",
    "Apna Bana Le Bhediya",
    "Shape of You Ed Sheeran",
    "Faded Alan Walker",
    "Shayad Love Aaj Kal",
]


@app.on_message(filters.command(["twin", "compatibility", "musictwin"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_twin(_, message: Message, _lang):
    """Compare music taste compatibility between two group members."""
    if not message.from_user:
        return
    u1 = message.from_user
    u2 = (
        message.reply_to_message.from_user
        if (
            message.reply_to_message
            and not getattr(message.reply_to_message, "forum_topic_created", None)
            and message.reply_to_message.from_user
        )
        else None
    )
    if not u2 and message.entities:
        for ent in message.entities:
            if getattr(ent, "user", None):
                u2 = ent.user
                break
    if not u2 or u2.id == u1.id:
        return await message.reply_text(
            "🧬 <b>ᴜsᴀɢᴇ :</b> ʀᴇᴘʟʏ ᴛᴏ ᴀ ғʀɪᴇɴᴅ's ᴍᴇssᴀɢᴇ ᴡɪᴛʜ <code>/twin</code> ᴛᴏ ᴄʜᴇᴄᴋ ᴍᴜsɪᴄ ᴛᴀsᴛᴇ sʏɴᴄ!",
            parse_mode=ParseMode.HTML,
        )

    chat_id = message.chat.id
    s1_raw, s2_raw, p1_raw, p2_raw, top_hits = await asyncio.gather(
        user_statsdb.find_one({"chat_id": chat_id, "user_id": u1.id}),
        user_statsdb.find_one({"chat_id": chat_id, "user_id": u2.id}),
        arcade_profilesdb.find_one({"user_id": u1.id}),
        arcade_profilesdb.find_one({"user_id": u2.id}),
        group_chartsdb.find({"chat_id": chat_id}).sort("plays", -1).limit(2).to_list(length=2),
    )
    s1, s2, p1, p2 = s1_raw or {}, s2_raw or {}, p1_raw or {}, p2_raw or {}

    t1, t2 = int(s1.get("tracks_played") or 0), int(s2.get("tracks_played") or 0)
    seed_mix = hashlib.sha1(f"{min(u1.id, u2.id)}:{max(u1.id, u2.id)}".encode()).digest()
    base_pct = 55 + (seed_mix[0] % 34)
    activity_bonus = 8 if (t1 > 0 and t2 > 0) else 0
    xp_bonus = 5 if (p1.get("xp") and p2.get("xp")) else 0
    score = min(99, base_pct + activity_bonus + xp_bonus)

    shared = ", ".join(html.escape(str(d.get("title") or "")[:28]) for d in top_hits) or "Group Radio Mix"
    vibe_label = "💖 ᴍᴜsɪᴄ sᴏᴜʟᴍᴀᴛᴇs!" if score >= 88 else ("🎧 ɢʀᴇᴀᴛ ᴊᴀᴍ ᴘᴀʀᴛɴᴇʀs!" if score >= 72 else "🎶 ᴄᴜʀɪᴏᴜs ᴅᴜᴏ!")

    await message.reply_text(
        f"🧬 <b>ᴍᴜsɪᴄ ᴛᴀsᴛᴇ ᴄᴏᴍᴘᴀᴛɪʙɪʟɪᴛʏ</b>\n\n"
        f"• {u1.mention} × {u2.mention}\n"
        f"• <b>sʏɴᴄ sᴄᴏʀᴇ :</b> <code>{score}%</code> — {vibe_label}\n"
        f"• <b>ɢʀᴏᴜᴘ ᴘʟᴀʏs :</b> <code>{t1}</code> ᴠs <code>{t2}</code>\n"
        f"• <b>sʜᴀʀᴇᴅ ɢʀᴏᴜᴘ ᴀɴᴛʜᴇᴍs :</b> <code>{shared}</code>",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )


async def _pick_lyric_question(chat_id: int) -> Dict[str, Any] | None:
    titles: List[str] = []
    with contextlib.suppress(Exception):
        async for d in group_chartsdb.find({"chat_id": chat_id}).limit(8):
            if d.get("title"):
                titles.append(str(d["title"]))
    with contextlib.suppress(Exception):
        async for d in track_cachedb.find({"mode": "audio"}).limit(12):
            if d.get("title"):
                titles.append(str(d["title"]))
    titles.extend(_LYRIC_SEED_SONGS)
    random.shuffle(titles)

    distractors_bank = ["dil", "pyaar", "raat", "khwab", "zindagi", "ishq", "yaad", "heart", "night", "love", "time", "light"]
    for t in titles[:5]:
        data = await fetch_lyrics_data(t)
        plain = str(data.get("plain") or "")
        lines = [re.sub(r"[^a-zA-Z0-9\s']", "", ln).strip() for ln in plain.splitlines()]
        good_lines = [ln for ln in lines if 4 <= len(ln.split()) <= 10]
        if not good_lines:
            continue
        random.shuffle(good_lines)
        for chosen in good_lines:
            words = chosen.split()
            blank_idx = next(
                (i for i in range(len(words) - 1, max(0, len(words) // 2) - 1, -1) if len(words[i]) >= 3),
                None,
            )
            if blank_idx is None:
                blank_idx = next((i for i, w in enumerate(words) if len(w) >= 3), None)
            if blank_idx is None:
                continue
            ans_word = words[blank_idx]
            masked = words[:]
            masked[blank_idx] = "____"
            prompt_line = " ".join(masked)
            wrong = [w for w in distractors_bank if w.lower() != ans_word.lower()]
            opts = [ans_word] + random.sample(wrong, 2)
            random.shuffle(opts)
            return {
                "song": str(data.get("title") or t)[:45],
                "line": prompt_line,
                "answer": ans_word,
                "options": opts,
                "correct_idx": opts.index(ans_word),
            }
    return None


async def _expire_lyric_quiz(chat_id: int, qid: str) -> None:
    await asyncio.sleep(30.0)
    q = _ACTIVE_LYRIC_QUIZ.get(chat_id)
    if not q or q.get("id") != qid:
        return
    _ACTIVE_LYRIC_QUIZ.pop(chat_id, None)
    with contextlib.suppress(Exception):
        await app.send_message(
            chat_id,
            f"⏰ <b>ʟʏʀɪᴄ ǫᴜɪᴢ ᴛɪᴍᴇᴅ ᴏᴜᴛ!</b>\n• <b>ᴍɪssɪɴɢ ᴡᴏʀᴅ :</b> <code>{html.escape(q['answer'])}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(filters.command(["lyricquiz", "finishlyric"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_lyricquiz(_, message: Message, _lang):
    """Finish-the-Lyric group quiz using real LRCLIB song lines (+XP)."""
    chat_id = message.chat.id
    if chat_id in _ACTIVE_LYRIC_QUIZ:
        return await message.reply_text("✍️ <b>ᴀ ʟʏʀɪᴄ ǫᴜɪᴢ ɪs ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ!</b>", parse_mode=ParseMode.HTML)
    if len(_ACTIVE_LYRIC_QUIZ) >= 64:
        _ACTIVE_LYRIC_QUIZ.pop(next(iter(_ACTIVE_LYRIC_QUIZ)), None)
    sentinel = {"id": "preparing"}
    _ACTIVE_LYRIC_QUIZ[chat_id] = sentinel
    try:
        status = await message.reply_text("✍️ <b>ᴘʀᴇᴘᴀʀɪɴɢ ғɪɴɪsʜ-ᴛʜᴇ-ʟʏʀɪᴄ ǫᴜɪᴢ...</b>", parse_mode=ParseMode.HTML)
        q_data = await _pick_lyric_question(chat_id)
        if not q_data:
            return await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ʟᴏᴀᴅ ʟʏʀɪᴄs ʀɪɢʜᴛ ɴᴏᴡ.</b>", parse_mode=ParseMode.HTML)

        qid = f"{int(time.time())}_{random.randint(10, 99)}"
        _ACTIVE_LYRIC_QUIZ[chat_id] = {
            "id": qid,
            "answer": q_data["answer"],
            "correct_idx": q_data["correct_idx"],
            "song": q_data["song"],
            "guessed": set(),
        }
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton(f"{i + 1}️⃣ {opt}", callback_data=f"lqz|{qid}|{i}")] for i, opt in enumerate(q_data["options"])]
        )
        await status.edit_text(
            f"✍️ <b>ғɪɴɪsʜ ᴛʜᴇ ʟʏʀɪᴄ!</b> (<code>30s</code>)\n\n"
            f"• <b>sᴏɴɢ :</b> <code>{html.escape(q_data['song'])}</code>\n"
            f"• <b>ʟɪɴᴇ :</b> <i>“{html.escape(q_data['line'])}”</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )
        spawn_task(_expire_lyric_quiz(chat_id, qid), name=f"lqz_{chat_id}")
    finally:
        if _ACTIVE_LYRIC_QUIZ.get(chat_id) is sentinel:
            _ACTIVE_LYRIC_QUIZ.pop(chat_id, None)


@app.on_callback_query(filters.regex(r"^lqz\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_lyric_quiz(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    qid, raw_idx = parts[1], parts[2]
    chat_id = callback.message.chat.id
    q = _ACTIVE_LYRIC_QUIZ.get(chat_id)
    if not q or q.get("id") != qid:
        return await callback.answer("⏰ Quiz ended!", show_alert=True)
    uid = callback.from_user.id
    if uid in q["guessed"]:
        return await callback.answer("You already guessed!", show_alert=True)
    q["guessed"].add(uid)
    idx = int(raw_idx) if raw_idx.isdigit() else -1
    if idx != q["correct_idx"]:
        return await callback.answer("❌ Wrong word!", show_alert=False)

    _ACTIVE_LYRIC_QUIZ.pop(chat_id, None)
    await callback.answer("🏆 Spot on! +XP awarded!")
    uname = callback.from_user.first_name or "Winner"
    prof = await update_arcade_profile(uid, uname, "lyricquiz", 80, quiz_win=True)
    schedule_quest_action(uid, "quiz", uname)
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            f"🏆 <b>ʟʏʀɪᴄ ᴍᴀsᴛᴇʀ :</b> {callback.from_user.mention}!\n\n"
            f"• <b>sᴏɴɢ :</b> <code>{html.escape(q['song'])}</code>\n"
            f"• <b>ᴍɪssɪɴɢ ᴡᴏʀᴅ :</b> <code>{html.escape(q['answer'])}</code>\n"
            f"• <b>ʀᴇᴡᴀʀᴅ :</b> <code>+{prof.get('xp_gained', 35)} xᴘ</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(filters.command(["djboard", "halloffame"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_djboard(_, message: Message, _lang):
    """Display the group's Top DJs, Most Played Anthem & Arcade Champion."""
    chat_id = message.chat.id
    djs, top_song, top_arc = await asyncio.gather(
        user_statsdb.find({"chat_id": chat_id}).sort("tracks_played", -1).limit(5).to_list(length=5),
        group_chartsdb.find({"chat_id": chat_id}).sort("plays", -1).limit(1).to_list(length=1),
        arcade_profilesdb.find({}).sort("xp", -1).limit(1).to_list(length=1),
    )

    medals = ["🥇", "🥈", "🥉"]
    dj_lines = []
    for i, u in enumerate(djs):
        b = medals[i] if i < 3 else f"<code>{i + 1}.</code>"
        mins = round(float(u.get("listen_sec") or 0) / 60.0, 1)
        dj_lines.append(
            f"{b} {html.escape(str(u.get('name') or 'DJ')[:24])} — <code>{int(u.get('tracks_played') or 0)} ᴘʟᴀʏs</code> (<code>{mins}m</code>)"
        )

    song_line = (
        f"<code>{html.escape(str(top_song[0].get('title') or '')[:42])}</code> ({int(top_song[0].get('plays') or 0)} plays)"
        if top_song
        else "<i>ɴᴏ ᴄʜᴀʀᴛs ʏᴇᴛ</i>"
    )
    if top_arc:
        xp = int(top_arc[0].get("xp") or 0)
        champ_line = f"{html.escape(str(top_arc[0].get('name') or 'Player')[:24])} · {rare_title_for_xp(xp)} (<code>{xp} xᴘ</code>)"
    else:
        champ_line = "<i>ɴᴏ ᴀʀᴄᴀᴅᴇ ʀᴜɴs ʏᴇᴛ</i>"

    await message.reply_text(
        f"🏆 <b>{html.escape((message.chat.title or 'ɢʀᴏᴜᴘ')[:26])} — ᴅᴊ ʜᴀʟʟ ᴏғ ғᴀᴍᴇ</b>\n\n"
        f"• <b>ᴛᴏᴘ ɢʀᴏᴜᴘ ᴀɴᴛʜᴇᴍ :</b> {song_line}\n"
        f"• <b>ɢʟᴏʙᴀʟ ᴀʀᴄᴀᴅᴇ ᴋɪɴɢ :</b> {champ_line}\n\n"
        f"<b>🎧 ᴛᴏᴘ ɢʀᴏᴜᴘ ᴅᴊs :</b>\n" + ("\n".join(dj_lines) if dj_lines else "<i>ᴘʟᴀʏ ᴛʀᴀᴄᴋs ɪɴ ᴠᴄ ᴛᴏ ʀᴀɴᴋ!</i>"),
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )
