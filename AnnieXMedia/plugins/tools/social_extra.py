# Authored By Certified Coders © 2025
"""Social Music Experiences: /save (/favs), /similar, and /musicdna visual Aura card."""
import asyncio
import contextlib
import hashlib
import html
import os
import time
from typing import Any, Dict, List, Tuple

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia import app
from AnnieXMedia.core.charts import arcade_profilesdb, group_chartsdb, user_statsdb
from AnnieXMedia.core.party_sync import is_track_blocked_for_chat, rare_title_for_xp, schedule_quest_action
from AnnieXMedia.core.prefetch import clean_song_title
from AnnieXMedia.core.webapp_api import enqueue_track_batch
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.plugins.play.playlist import playlistsdb
from AnnieXMedia.utils.database import get_cmode, get_lang, get_playtype, is_active_chat, is_maintenance
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.thumbnails import generate_music_dna_card
import config
from config import BANNED_USERS
from strings import get_string

_AURA_ARCHETYPES: tuple[tuple[tuple[str, ...], str, str, tuple[int, int, int]], ...] = (
    (("lofi", "slowed", "rain", "acoustic", "sad", "unplugged"), "Midnight Lofi Soul", "Finds peace in warm vinyl & rain-soaked chords", (0, 212, 255)),
    (("phonk", "bass", "remix", "edm", "club", "party", "dj"), "Crimson Bass Architect", "Turns every group VC into a late-night festival", (255, 77, 148)),
    (("retro", "90s", "kishore", "sanu", "classic", "old"), "Golden Era Curator", "Keeps timeless nostalgia alive in every queue", (255, 184, 77)),
    (("punjabi", "diljit", "ap dhillon", "karan", "bhangra", "hiphop", "rap"), "Neon Rhythm Captain", "Drives high-energy hooks & unstoppable hype", (16, 185, 129)),
)


def classify_music_aura(titles: List[str], tracks_played: int, xp: int) -> Tuple[str, str, Tuple[int, int, int]]:
    """Derive a user's Music DNA archetype from track keywords and activity."""
    blob = " ".join(titles).lower()
    for keywords, title, subtitle, rgb in _AURA_ARCHETYPES:
        if any(kw in blob for kw in keywords):
            return title, subtitle, rgb
    if tracks_played >= 30 or xp >= 400:
        return "Velvet Chart Ruler", "Always ahead on fresh drops & group anthems", (255, 77, 148)
    return "Aurora Melody Seeker", "Exploring fresh frequencies across every vibe", (157, 78, 221)


@app.on_message(filters.command(["save", "bookmark", "csave"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_save_current(_, message: Message):
    """Bookmark the currently playing Voice Chat track into your personal Saved Library."""
    if not message.from_user:
        return
    uid = message.from_user.id
    orig_cid = message.chat.id
    _ = get_string(await get_lang(orig_cid))
    cmd = (message.command[0] if message.command else "").lower()
    vc_cid = (await get_cmode(orig_cid)) if cmd == "csave" else (await get_cmode(orig_cid) or orig_cid)
    if cmd == "csave" and vc_cid is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))

    playing = db.get(vc_cid)
    if not playing or not isinstance(playing[0], dict) or not await is_active_chat(vc_cid):
        return await message.reply_text(_["queue_2"], reply_markup=close_markup(_))

    cur = playing[0]
    if cur.get("mystery"):
        return await message.reply_text(
            "❓ <b>ɢᴜᴇss ᴛʜᴇ ᴍʏsᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ sᴏɴɢ ғɪʀsᴛ!</b>",
            parse_mode=ParseMode.HTML,
        )

    title = str(cur.get("title") or "Saved Track").strip()[:120]
    vidid = str(cur.get("vidid") or "").strip()
    dur = str(cur.get("dur") or "3:30")[:16]
    if not vidid or vidid in ("telegram", "soundcloud", "file", "index", "live", "None") or len(vidid) != 11:
        # Attempt lightweight resolution so Saved Library can replay cleanly later
        try:
            res = await asyncio.wait_for(VideosSearch(clean_song_title(title), limit=1).next(), timeout=5.0)
            first = ((res or {}).get("result") or [None])[0]
            if isinstance(first, dict) and first.get("id"):
                vidid = str(first["id"])
        except Exception:
            pass
    if not vidid or len(vidid) != 11:
        return await message.reply_text(
            "⚠️ <b>ᴏɴʟʏ ʏᴏᴜᴛᴜʙᴇ-ʟɪɴᴋᴇᴅ ᴛʀᴀᴄᴋs ᴄᴀɴ ʙᴇ ʙᴏᴏᴋᴍᴀʀᴋᴇᴅ ᴛᴏ ʏᴏᴜʀ sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ.</b>",
            parse_mode=ParseMode.HTML,
        )

    doc = await playlistsdb.find_one({"user_id": uid})
    tracks = [t for t in ((doc or {}).get("tracks") or []) if isinstance(t, dict)]
    if any(t.get("vidid") == vidid for t in tracks):
        return await message.reply_text(
            f"❤️ <code>{html.escape(title[:48])}</code> <b>ɪs ᴀʟʀᴇᴀᴅʏ ɪɴ ʏᴏᴜʀ sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ!</b>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )

    entry = {
        "vidid": vidid,
        "title": title,
        "duration": dur,
        "thumb": f"https://img.youtube.com/vi/{vidid}/hqdefault.jpg",
        "link": f"https://www.youtube.com/watch?v={vidid}",
    }
    tracks = [entry] + tracks[:49]
    await playlistsdb.update_one(
        {"user_id": uid},
        {"$set": {"tracks": tracks, "updated_at": int(time.time())}},
        upsert=True,
    )
    schedule_quest_action(uid, "vibe", message.from_user.first_name or "Listener")
    await message.reply_text(
        f"❤️ <b>ʙᴏᴏᴋᴍᴀʀᴋᴇᴅ :</b> <code>{html.escape(title[:52])}</code>\n"
        f"• <b>sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ :</b> <code>{len(tracks)}/50</code> (sʏɴᴄᴇᴅ ᴡɪᴛʜ /app &amp; /playplaylist)",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )


@app.on_message(filters.command(["favs", "saved"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_favs(_, message: Message):
    """Display your personal bookmarked songs synced with the Mini App Saved Library."""
    if not message.from_user:
        return
    uid = message.from_user.id
    _ = get_string(await get_lang(message.chat.id))
    doc = await playlistsdb.find_one({"user_id": uid})
    tracks = [t for t in ((doc or {}).get("tracks") or []) if isinstance(t, dict)]
    if not tracks:
        return await message.reply_text(
            "📭 <b>ʏᴏᴜʀ sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ ɪs ᴇᴍᴘᴛʏ.</b>\n"
            "• ʀᴜɴ <code>/save</code> ᴡʜɪʟᴇ ᴀ sᴏɴɢ ɪs ᴘʟᴀʏɪɴɢ ᴏʀ <code>/importplaylist &lt;url&gt;</code>.",
            parse_mode=ParseMode.HTML,
        )
    lines = [f"❤️ <b>{message.from_user.mention}'s sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ ({len(tracks)}/50)</b>\n"]
    for i, t in enumerate(tracks[:15], 1):
        lines.append(
            f"<code>{i}.</code> {html.escape(str(t.get('title') or '')[:44])} · <code>{html.escape(str(t.get('duration') or '0:00'))}</code>"
        )
    if len(tracks) > 15:
        lines.append(f"\n<i>+{len(tracks) - 15} ᴍᴏʀᴇ ᴛʀᴀᴄᴋs ɪɴ /app → Play → Saved Library</i>")
    lines.append("\n<i>ʀᴜɴ <code>/playplaylist</code> ɪɴ ᴀɴʏ ɢʀᴏᴜᴘ ᴛᴏ ǫᴜᴇᴜᴇ ʏᴏᴜʀ ғᴀᴠs!</i>")
    await message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=close_markup(_))


@app.on_message(filters.command(["similar", "morelikethis", "csimilar"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_similar_tracks(_, message: Message):
    """Instantly queue 1-5 tracks with a similar vibe to the active VC song."""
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
    if cmd == "csimilar":
        vc_cid = await get_cmode(orig_cid)
        if vc_cid is None:
            return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))
    else:
        vc_cid = (await get_cmode(orig_cid)) or orig_cid

    playing = db.get(vc_cid)
    if not playing or not isinstance(playing[0], dict) or not await is_active_chat(vc_cid):
        return await message.reply_text(_["general_5"])

    cur = playing[0]
    if cur.get("mystery"):
        return await message.reply_text(
            "❓ <b>ᴍʏsᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ ɪs ᴀᴄᴛɪᴠᴇ — ɢᴜᴇss ғɪʀsᴛ!</b>",
            parse_mode=ParseMode.HTML,
        )

    count = 3
    if len(message.command or []) > 1 and message.command[1].isdigit():
        count = max(1, min(5, int(message.command[1])))

    seed_title = clean_song_title(str(cur.get("title") or ""))
    status = await message.reply_text(
        f"✨ <b>ғɪɴᴅɪɴɢ <code>{count}</code> sɪᴍɪʟᴀʀ ᴠɪʙᴇs ғᴏʀ</b> <code>{html.escape(seed_title[:42])}</code>...",
        parse_mode=ParseMode.HTML,
    )
    existing_vids = {str(it.get("vidid") or "") for it in playing if isinstance(it, dict)}
    candidates: List[Dict[str, Any]] = []
    try:
        res = await asyncio.wait_for(VideosSearch(f"{seed_title} similar songs mix", limit=12).next(), timeout=10.0)
        for item in (res or {}).get("result") or []:
            if not isinstance(item, dict):
                continue
            vid = str(item.get("id") or "")
            dur = str(item.get("duration") or "")
            t_title = str(item.get("title") or "")
            if not vid or not dur or vid in existing_vids:
                continue
            dur_s = time_to_seconds(dur)
            if dur_s and dur_s > config.DURATION_LIMIT:
                continue
            if await is_track_blocked_for_chat(orig_cid, t_title, dur_s):
                continue
            existing_vids.add(vid)
            candidates.append({"vidid": vid, "title": t_title, "duration": dur})
            if len(candidates) >= count:
                break
    except Exception:
        candidates = []

    if not candidates:
        with contextlib.suppress(Exception):
            await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғɪɴᴅ ғʀᴇsʜ sɪᴍɪʟᴀʀ ᴛʀᴀᴄᴋs ʀɪɢʜᴛ ɴᴏᴡ.</b>", parse_mode=ParseMode.HTML)
        return

    uname = message.from_user.mention if message.from_user else "Listener"
    cnt, err = await enqueue_track_batch(
        vc_cid, uid, uname, candidates, max_count=count, original_chat_id=orig_cid
    )
    if cnt == 0:
        with contextlib.suppress(Exception):
            await status.edit_text(f"❌ <code>{html.escape(err or 'Could not queue tracks')}</code>", parse_mode=ParseMode.HTML)
        return
    list_txt = "\n".join(f"<code>{i + 1}.</code> {html.escape(c['title'][:46])}" for i, c in enumerate(candidates[:cnt]))
    with contextlib.suppress(Exception):
        await status.edit_text(
            f"✨ <b>ǫᴜᴇᴜᴇᴅ <code>{cnt}</code> sɪᴍɪʟᴀʀ ᴛʀᴀᴄᴋs!</b>\n\n{list_txt}",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )


@app.on_message(filters.command(["musicdna", "aura", "myaura"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_music_dna(_, message: Message):
    """Generate a personalized visual Music DNA & Musical Aura card."""
    if not message.from_user:
        return
    uid = message.from_user.id
    uname = message.from_user.first_name or "Listener"
    chat_id = message.chat.id
    _ = get_string(await get_lang(chat_id))

    status = await message.reply_text("🧬 <b>ᴅᴇᴄᴏᴅɪɴɢ ʏᴏᴜʀ ᴍᴜsɪᴄ ᴅɴᴀ &amp; ᴀᴜʀᴀ...</b>", parse_mode=ParseMode.HTML)
    stat_q = {"chat_id": chat_id, "user_id": uid} if chat_id < 0 else {"user_id": uid}
    chart_q = {"chat_id": chat_id} if chat_id < 0 else {}
    u_stat_raw, arc_raw, pl_doc_raw, top_docs = await asyncio.gather(
        user_statsdb.find_one(stat_q),
        arcade_profilesdb.find_one({"user_id": uid}),
        playlistsdb.find_one({"user_id": uid}),
        group_chartsdb.find(chart_q).sort("plays", -1).limit(5).to_list(length=5),
    )
    u_stat, arc, pl_doc = u_stat_raw or {}, arc_raw or {}, pl_doc_raw or {}

    saved_titles = [str(t.get("title") or "") for t in (pl_doc.get("tracks") or []) if isinstance(t, dict)]
    chart_titles = [str(d.get("title") or "") for d in top_docs if isinstance(d, dict)]
    all_titles = saved_titles[:8] + chart_titles[:5]

    tracks_played = int(u_stat.get("tracks_played") or 0)
    listen_min = round(float(u_stat.get("listen_sec") or 0) / 60.0, 1)
    xp = int(arc.get("xp") or 0)
    lvl = int(arc.get("level") or 1)
    saved_cnt = len(saved_titles)
    rare = rare_title_for_xp(xp)

    aura_title, aura_sub, accent_rgb = classify_music_aura(all_titles, tracks_played, xp)
    seed_bytes = hashlib.sha1(f"{uid}:{aura_title}:{'|'.join(all_titles[:3])}".encode("utf-8", errors="ignore")).digest()
    dna_seed = int.from_bytes(seed_bytes[:4], "big")

    caption = (
        f"🧬 <b>ᴍᴜsɪᴄ ᴅɴᴀ — {message.from_user.mention}</b>\n\n"
        f"✨ <b>ᴀᴜʀᴀ :</b> <code>{html.escape(aura_title)}</code> (<i>{html.escape(rare)}</i>)\n"
        f"• <i>{html.escape(aura_sub)}</i>\n"
        f"• <b>ɢʀᴏᴜᴘ ᴘʟᴀʏs :</b> <code>{tracks_played}</code> (<code>{listen_min} ᴍɪɴ</code>)\n"
        f"• <b>ᴀʀᴄᴀᴅᴇ ʀᴀɴᴋ :</b> <code>ʟᴠ {lvl}</code> · <code>{xp} xᴘ</code> · <b>sᴀᴠᴇᴅ :</b> <code>{saved_cnt}</code>"
    )

    top_show = (saved_titles[:3] or chart_titles[:3])
    card_path = await generate_music_dna_card(
        uid,
        uname,
        aura_title,
        aura_sub,
        accent_rgb,
        [
            ("VC Tracks", str(tracks_played)),
            ("VC Minutes", f"{listen_min:.0f}m"),
            ("Level / XP", f"L{lvl} · {xp}"),
            ("Saved Library", f"{saved_cnt}/50"),
        ],
        top_show,
        dna_seed,
    )
    if card_path and await asyncio.to_thread(os.path.isfile, card_path):
        try:
            await message.reply_photo(
                photo=card_path,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=close_markup(_),
            )
            with contextlib.suppress(Exception):
                await status.delete()
            return
        except Exception:
            pass
        finally:
            with contextlib.suppress(OSError):
                await asyncio.to_thread(os.remove, card_path)
    with contextlib.suppress(Exception):
        await status.edit_text(caption, parse_mode=ParseMode.HTML, reply_markup=close_markup(_))
