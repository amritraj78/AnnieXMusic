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
_QUIZ_CATEGORIES: Dict[str, tuple[str, str]] = {
    "mix": ("🎲 ᴍɪx ʜɪᴛs", ""),
    "bollywood": ("🎬 ʙᴏʟʟʏᴡᴏᴏᴅ", "Top Hindi Bollywood Hits Songs"),
    "punjabi": ("🥃 ᴘᴜɴᴊᴀʙɪ", "Latest Punjabi Hit Songs Diljit AP Dhillon"),
    "lofi": ("🎧 ʟᴏ-ғɪ", "Hindi Lofi Chill Remix Songs"),
    "pop": ("🎤 ɢʟᴏʙᴀʟ ᴘᴏᴘ", "Top Global English Pop Hits"),
    "anime": ("⚡ ᴀɴɪᴍᴇ ᴏsᴛ", "Popular Anime Opening Songs"),
}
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
    proc = None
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
        try:
            await asyncio.wait_for(proc.communicate(), timeout=15.0)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
                await proc.wait()
            raise
        return proc.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 1024
    except asyncio.CancelledError:
        raise
    except Exception:
        return False


async def _pick_quiz_candidates(category: str = "mix", exclude_ids: set[str] | None = None) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    seen = set(exclude_ids or ())
    search_q = (_QUIZ_CATEGORIES.get(category) or _QUIZ_CATEGORIES["mix"])[1]

    if category == "mix":
        with contextlib.suppress(Exception):
            cursor = track_cachedb.find({"mode": "audio"}).limit(45)
            async for d in cursor:
                vid = str(d.get("vidid") or "")
                if vid and d.get("title") and vid not in seen:
                    docs.append({"vidid": vid, "title": str(d["title"]), "duration": str(d.get("duration") or "3:00")})
                    seen.add(vid)
    if len(docs) < 5:
        with contextlib.suppress(Exception):
            q_str = search_q or "Top Bollywood & Pop Hits"
            res = await asyncio.wait_for(VideosSearch(q_str, limit=12).next(), timeout=8.0)
            for item in (res or {}).get("result") or []:
                vid = str(item.get("id") or "")
                title = str(item.get("title") or "")
                if vid and title and vid not in seen:
                    docs.append({"vidid": vid, "title": title, "duration": str(item.get("duration") or "3:30")})
                    seen.add(vid)
    for f in _FALLBACK_POOL:
        if len(docs) >= 10:
            break
        if f["vidid"] not in seen:
            docs.append(f)
            seen.add(f["vidid"])
    random.shuffle(docs)
    return docs[:4]


def _quiz_menu_markup() -> InlineKeyboardMarkup:
    keys = list(_QUIZ_CATEGORIES.keys())
    rows = []
    for i in range(0, len(keys), 2):
        rows.append([
            InlineKeyboardButton(
                text=_QUIZ_CATEGORIES[k][0],
                callback_data=f"mquiz_cat|{k}|3",
            )
            for k in keys[i : i + 2]
        ])
    rows.append([InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close")])
    return InlineKeyboardMarkup(rows)


def _format_tournament_summary(scores: Dict[int, tuple[str, int]]) -> str:
    if not scores:
        return "ɴᴏ ᴡɪɴɴᴇʀꜱ ᴛʜɪꜱ ᴛᴏᴜʀɴᴀᴍᴇɴᴛ."
    ranked = sorted(scores.items(), key=lambda kv: kv[1][1], reverse=True)
    medals = ["🥇", "🥈", "🥉"]
    lines = []
    for idx, (_uid, (name, pts)) in enumerate(ranked[:5]):
        badge = medals[idx] if idx < len(medals) else f"<code>{idx + 1}.</code>"
        lines.append(f"{badge} {html.escape(name[:26])} — <b>{pts}</b> ᴡɪɴ{'ꜱ' if pts != 1 else ''}")
    return "\n".join(lines)


async def _launch_quiz_round(
    chat_id: int,
    starter_id: int,
    category: str,
    round_num: int,
    total_rounds: int,
    scores: Dict[int, tuple[str, int]],
    used_ids: set[str],
    status_msg: Message | None = None,
) -> None:
    prep_id = f"prep_{int(time.time())}_{random.randint(100, 999)}"
    _ACTIVE_QUIZZES[chat_id] = {
        "id": prep_id,
        "status": "preparing",
        "answer": "",
        "starter_id": starter_id,
        "category": category,
        "round_num": round_num,
        "total_rounds": total_rounds,
        "scores": scores,
        "used_ids": used_ids,
        "created_at": time.time(),
    }
    try:
        choices = await _pick_quiz_candidates(category, used_ids)
        if len(choices) < 4:
            cur = _ACTIVE_QUIZZES.get(chat_id)
            if cur and cur.get("id") == prep_id:
                _ACTIVE_QUIZZES.pop(chat_id, None)
            err = "❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ʟᴏᴀᴅ ᴇɴᴏᴜɢʜ ꜱᴏɴɢꜱ ꜰᴏʀ ǫᴜɪᴢ.</b>"
            if status_msg:
                with contextlib.suppress(Exception):
                    await status_msg.edit_text(err, parse_mode=ParseMode.HTML)
            else:
                with contextlib.suppress(Exception):
                    await app.send_message(chat_id, err, parse_mode=ParseMode.HTML)
            if total_rounds > 1 and round_num > 1:
                summary = _format_tournament_summary(scores)
                with contextlib.suppress(Exception):
                    await app.send_message(
                        chat_id,
                        f"🏆 <b>ᴍᴜꜱɪᴄ ǫᴜɪᴢ ᴛᴏᴜʀɴᴀᴍᴇɴᴛ ꜰɪɴɪꜱʜᴇᴅ!</b>\n\n{summary}",
                        parse_mode=ParseMode.HTML,
                    )
            return

        cur = _ACTIVE_QUIZZES.get(chat_id)
        if not cur or cur.get("id") != prep_id:
            return

        target = choices[0]
        used_ids.add(target["vidid"])
        options = [_short_title(c["title"]) for c in choices]
        correct_title = options[0]
        indexed = list(enumerate(options))
        random.shuffle(indexed)
        correct_idx = next(pos for pos, (orig_i, _) in enumerate(indexed) if orig_i == 0)
        shown_options = [lbl for _, lbl in indexed]

        quiz_id = f"{int(time.time())}_{random.randint(100, 999)}"
        buttons = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton(f"{i + 1}️⃣ {lbl[:28]}", callback_data=f"mquiz|{quiz_id}|{i}")]
                for i, lbl in enumerate(shown_options)
            ]
        )
        clue_txt = _mask_clue(correct_title)
        cat_label = (_QUIZ_CATEGORIES.get(category) or _QUIZ_CATEGORIES["mix"])[0]
        round_hdr = f" · ʀᴏᴜɴᴅ <code>{round_num}/{total_rounds}</code>" if total_rounds > 1 else ""
        cap = (
            f"🎵 <b>ɢᴜᴇꜱꜱ ᴛʜᴇ ꜱᴏɴɢ!</b> (<code>45s</code>{round_hdr})\n"
            f"• <b>ᴘᴀᴄᴋ :</b> {cat_label}\n"
            f"• <b>ᴄʟᴜᴇ :</b> <code>{html.escape(clue_txt)}</code>\n"
            f"• <b>ᴅᴜʀᴀᴛɪᴏɴ :</b> <code>{html.escape(target['duration'])}</code>\n\n"
            "ꜰɪʀꜱᴛ ᴄᴏʀʀᴇᴄᴛ ᴀɴꜱᴡᴇʀ ᴡɪɴꜱ +xᴘ &amp; ǫᴜɪᴢ ꜱᴛʀᴇᴀᴋ 🏆"
        )

        sent_voice = False
        posted = False
        cached_audio = await download_from_tg_cache(target["vidid"], is_video=False, title=correct_title)
        cur = _ACTIVE_QUIZZES.get(chat_id)
        if not cur or cur.get("id") != prep_id:
            return
        if cached_audio and os.path.isfile(cached_audio):
            with tempfile.TemporaryDirectory(prefix="mqz_") as tmp:
                clip_path = os.path.join(tmp, "snippet.ogg")
                if await _slice_audio_clip(cached_audio, clip_path):
                    with contextlib.suppress(Exception):
                        await app.send_voice(
                            chat_id,
                            voice=clip_path,
                            caption=cap,
                            parse_mode=ParseMode.HTML,
                            reply_markup=buttons,
                        )
                        sent_voice = True
                        posted = True

        if status_msg:
            with contextlib.suppress(Exception):
                await status_msg.delete()
        if not sent_voice:
            with contextlib.suppress(Exception):
                await app.send_message(chat_id, cap, parse_mode=ParseMode.HTML, reply_markup=buttons)
                posted = True
        cur = _ACTIVE_QUIZZES.get(chat_id)
        if not posted or not cur or cur.get("id") != prep_id:
            if cur and cur.get("id") == prep_id:
                _ACTIVE_QUIZZES.pop(chat_id, None)
            return

        exp_task = spawn_task(_expire_quiz(chat_id, quiz_id), name=f"quiz_exp_{chat_id}")
        _ACTIVE_QUIZZES[chat_id] = {
            "id": quiz_id,
            "status": "active",
            "answer": correct_title,
            "correct_idx": correct_idx,
            "options": shown_options,
            "starter_id": starter_id,
            "category": category,
            "round_num": round_num,
            "total_rounds": total_rounds,
            "scores": scores,
            "used_ids": used_ids,
            "guessed_users": set(),
            "created_at": time.time(),
            "task": exp_task,
        }
    except Exception:
        cur = _ACTIVE_QUIZZES.get(chat_id)
        if cur and cur.get("id") == prep_id:
            _ACTIVE_QUIZZES.pop(chat_id, None)
        raise


async def _advance_or_finish_quiz(chat_id: int, q: Dict[str, Any]) -> None:
    round_num = int(q.get("round_num") or 1)
    total_rounds = int(q.get("total_rounds") or 1)
    scores = q.get("scores") or {}
    if round_num < total_rounds:
        async def _next_round_sleep() -> None:
            try:
                await asyncio.sleep(2.5)
            except asyncio.CancelledError:
                return
            cur_st = _ACTIVE_QUIZZES.get(chat_id)
            if not cur_st or cur_st.get("status") != "sleeping" or cur_st.get("id") != q.get("id"):
                return
            await _launch_quiz_round(
                chat_id=chat_id,
                starter_id=int(q.get("starter_id") or 0),
                category=str(q.get("category") or "mix"),
                round_num=round_num + 1,
                total_rounds=total_rounds,
                scores=scores,
                used_ids=q.get("used_ids") or set(),
            )

        sleep_task = spawn_task(_next_round_sleep(), name=f"quiz_next_{chat_id}")
        _ACTIVE_QUIZZES[chat_id] = {
            "id": q.get("id"),
            "status": "sleeping",
            "answer": q.get("answer") or "",
            "starter_id": q.get("starter_id") or 0,
            "task": sleep_task,
        }
    elif total_rounds > 1:
        summary = _format_tournament_summary(scores)
        with contextlib.suppress(Exception):
            await app.send_message(
                chat_id,
                f"🏆 <b>ᴍᴜꜱɪᴄ ǫᴜɪᴢ ᴛᴏᴜʀɴᴀᴍᴇɴᴛ ꜰɪɴɪꜱʜᴇᴅ!</b>\n\n{summary}",
                parse_mode=ParseMode.HTML,
            )


async def _expire_quiz(chat_id: int, quiz_id: str) -> None:
    try:
        await asyncio.sleep(_QUIZ_TIMEOUT_SEC)
    except asyncio.CancelledError:
        return
    q = _ACTIVE_QUIZZES.get(chat_id)
    if not q or q.get("id") != quiz_id or q.get("status") != "active":
        return
    _ACTIVE_QUIZZES.pop(chat_id, None)
    ans = html.escape(q["answer"])
    with contextlib.suppress(Exception):
        await app.send_message(
            chat_id,
            f"⏰ <b>ᴍᴜꜱɪᴄ ǫᴜɪᴢ ᴛɪᴍᴇᴅ ᴏᴜᴛ!</b>\n\n• <b>ᴄᴏʀʀᴇᴄᴛ ꜱᴏɴɢ :</b> <code>{ans}</code>",
            parse_mode=ParseMode.HTML,
        )
    await _advance_or_finish_quiz(chat_id, q)


@app.on_message(filters.command(["quiz", "musicquiz"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_quiz(_, message: Message):
    chat_id = message.chat.id
    args = [a.strip().lower() for a in (message.command or [])[1:] if a.strip()]
    arg = args[0] if args else ""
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
        if q.get("task") and not q["task"].done():
            q["task"].cancel()
        ans_line = f"\n• <b>ᴀɴꜱᴡᴇʀ :</b> <code>{html.escape(q['answer'])}</code>" if q.get("answer") else ""
        return await message.reply_text(
            f"🛑 <b>ǫᴜɪᴢ ꜱᴛᴏᴘᴘᴇᴅ!</b>{ans_line}",
            parse_mode=ParseMode.HTML,
        )

    if arg in ("menu", "packs", "pack"):
        return await message.reply_text(
            "🎵 <b>ᴄʜᴏᴏꜱᴇ ᴀ ᴍᴜꜱɪᴄ ǫᴜɪᴢ ᴘᴀᴄᴋ (3 ʀᴏᴜɴᴅꜱ) :</b>",
            parse_mode=ParseMode.HTML,
            reply_markup=_quiz_menu_markup(),
        )

    if chat_id in _ACTIVE_QUIZZES:
        return await message.reply_text(
            "🎵 <b>ᴀ ᴍᴜꜱɪᴄ ǫᴜɪᴢ ɪꜱ ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ ʜᴇʀᴇ!</b>\nᴀɴꜱᴡᴇʀ ɪᴛ ᴏʀ ᴜꜱᴇ /quiz stop.",
            parse_mode=ParseMode.HTML,
        )

    if len(_ACTIVE_QUIZZES) >= 64:
        _ACTIVE_QUIZZES.pop(next(iter(_ACTIVE_QUIZZES)), None)

    category = "mix"
    rounds = 1
    for tok in args:
        if tok in _QUIZ_CATEGORIES:
            category = tok
        elif tok.isdigit():
            rounds = max(1, min(5, int(tok)))

    prep = await message.reply_text("🎧 <b>ᴘʀᴇᴘᴀʀɪɴɢ ɢʀᴏᴜᴘ ᴍᴜsɪᴄ ǫᴜɪᴢ...</b>", parse_mode=ParseMode.HTML)
    await _launch_quiz_round(
        chat_id=chat_id,
        starter_id=message.from_user.id if message.from_user else 0,
        category=category,
        round_num=1,
        total_rounds=rounds,
        scores={},
        used_ids=set(),
        status_msg=prep,
    )


@app.on_callback_query(filters.regex(r"^mquiz_cat\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_music_quiz_pack(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    cat, raw_rounds = parts[1], parts[2]
    chat_id = callback.message.chat.id
    if chat_id in _ACTIVE_QUIZZES:
        return await callback.answer("🎵 ᴀ ǫᴜɪᴢ ɪꜱ ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ!", show_alert=True)
    rounds = max(1, min(5, int(raw_rounds))) if raw_rounds.isdigit() else 3
    category = cat if cat in _QUIZ_CATEGORIES else "mix"
    await callback.answer(f"▶ ꜱᴛᴀʀᴛɪɴɢ ({rounds} ʀᴏᴜɴᴅꜱ)!")
    with contextlib.suppress(Exception):
        await callback.edit_message_text("🎧 <b>ᴘʀᴇᴘᴀʀɪɴɢ ǫᴜɪᴢ ᴘᴀᴄᴋ...</b>", parse_mode=ParseMode.HTML)
    await _launch_quiz_round(
        chat_id=chat_id,
        starter_id=callback.from_user.id,
        category=category,
        round_num=1,
        total_rounds=rounds,
        scores={},
        used_ids=set(),
        status_msg=callback.message,
    )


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
    if q.get("task") and not q["task"].done():
        q["task"].cancel()
    scores = q.get("scores") if isinstance(q.get("scores"), dict) else {}
    uname = callback.from_user.first_name or "Winner"
    prev_pts = scores.get(uid, (uname, 0))[1]
    scores[uid] = (uname, prev_pts + 1)

    await callback.answer("🏆 ᴄᴏʀʀᴇᴄᴛ! +xᴘ ᴇᴀʀɴᴇᴅ!")
    prof = await update_arcade_profile(
        uid, uname, "quiz", 100, quiz_win=True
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
    spawn_task(_advance_or_finish_quiz(chat_id, q), name=f"quiz_next_{chat_id}")
