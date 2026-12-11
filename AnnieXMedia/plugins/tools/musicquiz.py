# Authored By Certified Coders © 2025
"""Group Guess-the-Song Music Quiz (/quiz) backed by Telegram Track Cache & Arcade XP."""
import asyncio
import contextlib
import html
import os
import random
import tempfile
import time
from typing import Any, Dict, List

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia import app
from AnnieXMedia.core.charts import update_arcade_profile
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.core.track_cache import download_from_tg_cache, track_cachedb
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.tuning import FFMPEG_THREADS
from config import BANNED_USERS, OWNER_ID

_ACTIVE_QUIZZES: Dict[int, Dict[str, Any]] = {}
_FALLBACK_POOL = [
    {"vidid": "dQw4w9WgXcQ", "title": "Never Gonna Give You Up - Rick Astley", "duration": "3:33"},
    {"vidid": "kJQP7kiw5Fk", "title": "Despacito - Luis Fonsi", "duration": "4:41"},
    {"vidid": "JGwWNGJdvx8", "title": "Shape of You - Ed Sheeran", "duration": "3:53"},
    {"vidid": "fJ9rUzIMcZQ", "title": "Bohemian Rhapsody - Queen", "duration": "5:55"},
    {"vidid": "60ItHLz5WEA", "title": "Faded - Alan Walker", "duration": "3:32"},
    {"vidid": "09R8_2nJtjg", "title": "Sugar - Maroon 5", "duration": "5:01"},
]
_QUIZ_TIMEOUT_SEC = 45.0


def _short_title(raw: str) -> str:
    txt = str(raw or "").split("|")[0].split("(")[0].split("[")[0].strip()
    return (txt[:46] or str(raw or "Track")[:46])


def _mask_clue(title: str) -> str:
    words = title.split()
    masked = []
    for w in words[:8]:
        if len(w) <= 2 or not any(c.isalnum() for c in w):
            masked.append(w)
        else:
            masked.append(w[0] + "▪️" * min(len(w) - 1, 5))
    return " ".join(masked)


async def _slice_audio_clip(src_path: str, out_path: str) -> bool:
    """Extract a crisp 18s Opus snippet cleanly in 1 thread for Quiz voice playback."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-y",
            "-ss",
            "20",
            "-t",
            "18",
            "-i",
            src_path,
            "-vn",
            "-threads",
            FFMPEG_THREADS,
            "-ac",
            "1",
            "-ar",
            "24000",
            "-b:a",
            "40k",
            "-c:a",
            "libopus",
            out_path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.communicate(), timeout=15.0)
        return proc.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 1024
    except Exception:
        return False


async def _pick_quiz_candidates() -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    with contextlib.suppress(Exception):
        cursor = track_cachedb.find({"mode": "audio"}).limit(40)
        async for d in cursor:
            if d.get("vidid") and d.get("title"):
                docs.append({"vidid": str(d["vidid"]), "title": str(d["title"]), "duration": str(d.get("duration") or "3:00")})
    if len(docs) < 4:
        with contextlib.suppress(Exception):
            res = await asyncio.wait_for(VideosSearch("Top Bollywood & Pop Hits", limit=8).next(), timeout=8.0)
            for item in (res or {}).get("result") or []:
                vid = str(item.get("id") or "")
                title = str(item.get("title") or "")
                if vid and title and not any(x["vidid"] == vid for x in docs):
                    docs.append({"vidid": vid, "title": title, "duration": str(item.get("duration") or "3:30")})
    for f in _FALLBACK_POOL:
        if len(docs) >= 8:
            break
        if not any(x["vidid"] == f["vidid"] for x in docs):
            docs.append(f)
    random.shuffle(docs)
    return docs[:4]


async def _expire_quiz(chat_id: int, quiz_id: str) -> None:
    await asyncio.sleep(_QUIZ_TIMEOUT_SEC)
    q = _ACTIVE_QUIZZES.get(chat_id)
    if not q or q.get("id") != quiz_id:
        return
    _ACTIVE_QUIZZES.pop(chat_id, None)
    ans = html.escape(q["answer"])
    with contextlib.suppress(Exception):
        await app.send_message(
            chat_id,
            f"⏰ <b>ᴍᴜsɪᴄ ǫᴜɪᴢ ᴛɪᴍᴇᴅ ᴏᴜᴛ!</b>\n\n• <b>ᴄᴏʀʀᴇᴄᴛ sᴏɴɢ :</b> <code>{ans}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(filters.command(["quiz", "musicquiz"]) & filters.group & ~BANNED_USERS)
@capture_err
async def cmd_quiz(_, message: Message):
    chat_id = message.chat.id
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    if arg in ("stop", "end", "cancel"):
        q = _ACTIVE_QUIZZES.get(chat_id)
        if not q:
            return await message.reply_text("ℹ️ <b>ɴᴏ ᴀᴄᴛɪᴠᴇ ᴍᴜsɪᴄ ǫᴜɪᴢ ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)
        uid = message.from_user.id if message.from_user else 0
        allowed = uid == OWNER_ID or uid == q.get("starter_id")
        if not allowed and uid:
            with contextlib.suppress(Exception):
                m = await app.get_chat_member(chat_id, uid)
                allowed = m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
        if not allowed:
            return await message.reply_text("🚫 <b>ᴏɴʟʏ ᴀᴅᴍɪɴs ᴏʀ ǫᴜɪᴢ sᴛᴀʀᴛᴇʀ ᴄᴀɴ sᴛᴏᴘ ᴛʜɪs ǫᴜɪᴢ.</b>", parse_mode=ParseMode.HTML)
        _ACTIVE_QUIZZES.pop(chat_id, None)
        return await message.reply_text(
            f"🛑 <b>ǫᴜɪᴢ sᴛᴏᴘᴘᴇᴅ!</b>\n• <b>ᴀɴsᴡᴇʀ :</b> <code>{html.escape(q['answer'])}</code>",
            parse_mode=ParseMode.HTML,
        )

    if chat_id in _ACTIVE_QUIZZES:
        return await message.reply_text(
            "🎵 <b>ᴀ ᴍᴜsɪᴄ ǫᴜɪᴢ ɪs ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ ʜᴇʀᴇ!</b>\n<i>ᴀɴsᴡᴇʀ ɪᴛ ᴏʀ ᴜsᴇ /quiz stop.</i>",
            parse_mode=ParseMode.HTML,
        )

    if len(_ACTIVE_QUIZZES) >= 64:
        _ACTIVE_QUIZZES.pop(next(iter(_ACTIVE_QUIZZES)), None)

    prep = await message.reply_text("🎧 <b>ᴘʀᴇᴘᴀʀɪɴɢ ɢʀᴏᴜᴘ ᴍᴜsɪᴄ ǫᴜɪᴢ...</b>", parse_mode=ParseMode.HTML)
    choices = await _pick_quiz_candidates()
    if len(choices) < 4:
        return await prep.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ʟᴏᴀᴅ ᴇɴᴏᴜɢʜ sᴏɴɢs ғᴏʀ ǫᴜɪᴢ.</b>", parse_mode=ParseMode.HTML)

    target = choices[0]
    options = [_short_title(c["title"]) for c in choices]
    correct_title = options[0]
    indexed = list(enumerate(options))
    random.shuffle(indexed)
    correct_idx = next(pos for pos, (orig_i, _) in enumerate(indexed) if orig_i == 0)
    shown_options = [lbl for _, lbl in indexed]

    quiz_id = f"{int(time.time())}_{random.randint(100, 999)}"
    _ACTIVE_QUIZZES[chat_id] = {
        "id": quiz_id,
        "answer": correct_title,
        "correct_idx": correct_idx,
        "options": shown_options,
        "starter_id": message.from_user.id if message.from_user else 0,
        "guessed_users": set(),
        "created_at": time.time(),
    }

    buttons = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"{i + 1}️⃣ {lbl[:28]}", callback_data=f"mquiz|{quiz_id}|{i}")]
            for i, lbl in enumerate(shown_options)
        ]
    )
    clue_txt = _mask_clue(correct_title)
    cap = (
        "🎵 <b>ɢᴜᴇss ᴛʜᴇ sᴏɴɢ!</b> (<code>45s</code>)\n\n"
        f"• <b>ᴄʟᴜᴇ :</b> <code>{html.escape(clue_txt)}</code>\n"
        f"• <b>ᴅᴜʀᴀᴛɪᴏɴ :</b> <code>{html.escape(target['duration'])}</code>\n\n"
        "<i>ғɪʀsᴛ ᴄᴏʀʀᴇᴄᴛ ᴀɴsᴡᴇʀ ᴡɪɴs +xᴘ &amp; ǫᴜɪᴢ sᴛʀᴇᴀᴋ 🏆</i>"
    )

    sent_voice = False
    cached_audio = await download_from_tg_cache(target["vidid"], is_video=False, title=correct_title)
    if cached_audio and os.path.isfile(cached_audio):
        with tempfile.TemporaryDirectory(prefix="mqz_") as tmp:
            clip_path = os.path.join(tmp, "snippet.ogg")
            if await _slice_audio_clip(cached_audio, clip_path):
                with contextlib.suppress(Exception):
                    await message.reply_voice(
                        voice=clip_path,
                        caption=cap,
                        parse_mode=ParseMode.HTML,
                        reply_markup=buttons,
                    )
                    sent_voice = True

    with contextlib.suppress(Exception):
        await prep.delete()
    if not sent_voice:
        await message.reply_text(cap, parse_mode=ParseMode.HTML, reply_markup=buttons)
    spawn_task(_expire_quiz(chat_id, quiz_id), name=f"quiz_exp_{chat_id}")


@app.on_callback_query(filters.regex(r"^mquiz\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_music_quiz(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    qid, raw_idx = parts[1], parts[2]
    chat_id = callback.message.chat.id
    q = _ACTIVE_QUIZZES.get(chat_id)
    if not q or q.get("id") != qid:
        return await callback.answer("⏰ ᴛʜɪs ǫᴜɪᴢ ʜᴀs ᴀʟʀᴇᴀᴅʏ ᴇɴᴅᴇᴅ!", show_alert=True)

    uid = callback.from_user.id
    if uid in q["guessed_users"]:
        return await callback.answer("🙃 ʏᴏᴜ ᴀʟʀᴇᴀᴅʏ ᴜsᴇᴅ ʏᴏᴜʀ ɢᴜᴇss ғᴏʀ ᴛʜɪs ʀᴏᴜɴᴅ!", show_alert=True)
    q["guessed_users"].add(uid)

    try:
        picked = int(raw_idx)
    except ValueError:
        return await callback.answer()

    if picked != q["correct_idx"]:
        return await callback.answer("❌ ɴᴏᴘᴇ! sᴏᴍᴇᴏɴᴇ ᴇʟsᴇ ᴄᴀɴ sᴛɪʟʟ ᴡɪɴ ᴛʜɪs ʀᴏᴜɴᴅ!", show_alert=False)

    _ACTIVE_QUIZZES.pop(chat_id, None)
    await callback.answer("🏆 ᴄᴏʀʀᴇᴄᴛ! +xᴘ ᴇᴀʀɴᴇᴅ!")
    prof = await update_arcade_profile(
        uid, callback.from_user.first_name or "Winner", "quiz", 100, quiz_win=True
    )
    ans = html.escape(q["answer"])
    win_txt = (
        f"🏆 <b>ǫᴜɪᴢ ᴡɪɴɴᴇʀ :</b> {callback.from_user.mention}!\n\n"
        f"• <b>sᴏɴɢ :</b> <code>{ans}</code>\n"
        f"• <b>ʀᴇᴡᴀʀᴅ :</b> <code>+{prof.get('xp_gained', 40)} xᴘ</code> "
        f"(ʟᴠ <code>{prof.get('level', 1)}</code> · 🔥 <code>{prof.get('streak_days', 1)}ᴅ sᴛʀᴇᴀᴋ</code>)"
    )
    with contextlib.suppress(Exception):
        if callback.message.voice or callback.message.audio:
            await callback.edit_message_caption(win_txt, parse_mode=ParseMode.HTML)
        else:
            await callback.edit_message_text(win_txt, parse_mode=ParseMode.HTML)
