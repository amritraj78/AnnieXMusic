# Authored By Certified Coders © 2025
"""Telegram /lyrics, /song (/dl), and /artist commands powered by LRCLIB & Telegram Track Cache."""
import asyncio
import contextlib
import html
import os
import re

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia import YouTube, app
from AnnieXMedia.core.lyrics_utils import fetch_lyrics_data
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.core.track_cache import is_path_pinned
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import get_cmode
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup, track_markup
from AnnieXMedia.utils.pastebin import ANNIEBIN
import config
from config import BANNED_USERS


_SONG_DL_SEM = asyncio.Semaphore(2)
_VALID_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


@app.on_message(filters.command(["lyrics", "lyric"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_lyrics(_, message: Message, _lang):
    """Fetch synced/plain lyrics for the specified song or currently playing VC track."""
    raw = (message.text or "").split(None, 1)
    query = raw[1].strip() if len(raw) > 1 else ""
    target_sec = 0
    if not query and message.chat.id < 0:
        vc_cid = await get_cmode(message.chat.id) or message.chat.id
        playing = db.get(vc_cid) or []
        if playing and isinstance(playing[0], dict):
            query = str(playing[0].get("title") or "").strip()
            target_sec = int(playing[0].get("seconds") or 0)

    if len(query) < 2:
        return await message.reply_text(
            "📜 <b>ᴜsᴀɢᴇ :</b> <code>/lyrics &lt;song name&gt;</code> (ᴏʀ ʀᴜɴ <code>/lyrics</code> ᴡʜɪʟᴇ ᴀ sᴏɴɢ ᴘʟᴀʏs ɪɴ ᴠᴄ).",
            parse_mode=ParseMode.HTML,
        )

    status = await message.reply_text("📜 <b>ғᴇᴛᴄʜɪɴɢ sʏɴᴄᴇᴅ ʟʏʀɪᴄs...</b>", parse_mode=ParseMode.HTML)
    data = await fetch_lyrics_data(query[:140], target_sec=target_sec)
    if not data.get("found"):
        with contextlib.suppress(Exception):
            await status.edit_text("❌ <b>ʟʏʀɪᴄs ɴᴏᴛ ғᴏᴜɴᴅ ғᴏʀ ᴛʜɪs sᴏɴɢ.</b>", parse_mode=ParseMode.HTML)
        return

    title = html.escape(str(data.get("title") or query)[:70])
    artist = html.escape(str(data.get("artist") or "")[:50])
    plain = str(data.get("plain") or "").strip()
    hdr = f"📜 <b>{title}</b>" + (f" — <i>{artist}</i>" if artist else "") + "\n\n"
    if len(plain) > 3500:
        paste_link = None
        with contextlib.suppress(Exception):
            paste_link = await ANNIEBIN(plain)
        body_txt = html.escape(plain[:3200]) + "\n\n…"
        if paste_link:
            body_txt += f"\n🔗 <a href=\"{html.escape(paste_link)}\">ғᴜʟʟ ʟʏʀɪᴄs</a>"
    else:
        body_txt = f"<blockquote>{html.escape(plain)}</blockquote>"
    with contextlib.suppress(Exception):
        await status.edit_text(
            hdr + body_txt,
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )


@app.on_message(filters.command(["song", "dl"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_song(_, message: Message, _lang):
    """Download an audio MP3 or video MP4 from YouTube (cached via Telegram Track Cache)."""
    raw = (message.text or "").split(None, 1)
    query = raw[1].strip() if len(raw) > 1 else ""
    if not query and message.chat.id < 0:
        vc_cid = await get_cmode(message.chat.id) or message.chat.id
        playing = db.get(vc_cid) or []
        if playing and isinstance(playing[0], dict):
            vid_cur = str(playing[0].get("vidid") or "")
            if len(vid_cur) == 11:
                query = vid_cur
            else:
                query = str(playing[0].get("title") or "")

    if len(query) < 2:
        return await message.reply_text(
            "🎧 <b>ᴜsᴀɢᴇ :</b> <code>/song &lt;song name or youtube link&gt;</code>",
            parse_mode=ParseMode.HTML,
        )

    status = await message.reply_text("🔎 <b>sᴇᴀʀᴄʜɪɴɢ ғᴏʀ sᴏɴɢ ᴅᴏᴡɴʟᴏᴀᴅ...</b>", parse_mode=ParseMode.HTML)
    try:
        details, vidid = await YouTube.track(query)
    except Exception:
        return await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғɪɴᴅ ᴛʜᴀᴛ ᴛʀᴀᴄᴋ.</b>", parse_mode=ParseMode.HTML)

    if not vidid or not details.get("duration_min"):
        return await status.edit_text("⚠️ <b>ʟɪᴠᴇ sᴛʀᴇᴀᴍs ᴄᴀɴɴᴏᴛ ʙᴇ ᴅᴏᴡɴʟᴏᴀᴅᴇᴅ.</b>", parse_mode=ParseMode.HTML)

    title = html.escape(str(details.get("title") or "Track")[:65])
    dur = html.escape(str(details.get("duration_min") or "0:00"))
    uid = message.from_user.id if message.from_user else 0
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎵 ᴀᴜᴅɪᴏ (ᴍᴘ3)", callback_data=f"songdl|a|{vidid}|{uid}"),
                InlineKeyboardButton("🎬 ᴠɪᴅᴇᴏ (ᴍᴘ4)", callback_data=f"songdl|v|{vidid}|{uid}"),
            ],
            [InlineKeyboardButton("✖️ ᴄʟᴏsᴇ", callback_data="close")],
        ]
    )
    with contextlib.suppress(Exception):
        await status.edit_text(
            f"⬇️ <b>ʀᴇᴀᴅʏ ᴛᴏ ᴅᴏᴡɴʟᴏᴀᴅ</b>\n\n• <b>ᴛʀᴀᴄᴋ :</b> <code>{title}</code>\n• <b>ᴅᴜʀᴀᴛɪᴏɴ :</b> <code>{dur}</code>\n\n<i>ᴄʜᴏᴏsᴇ ᴀᴜᴅɪᴏ ᴏʀ ᴠɪᴅᴇᴏ ғᴏʀᴍᴀᴛ ʙᴇʟᴏᴡ:</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=kb,
        )


@app.on_callback_query(filters.regex(r"^songdl\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_song_dl(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 4:
        return await callback.answer()
    mode, vidid, raw_uid = parts[1], parts[2], parts[3]
    if mode not in ("a", "v") or not _VALID_YT_ID_RE.match(vidid):
        return await callback.answer("Invalid download request.", show_alert=True)
    if raw_uid.isdigit() and int(raw_uid) != 0 and callback.from_user.id != int(raw_uid):
        return await callback.answer("Run /song yourself to download.", show_alert=True)

    is_video = mode == "v"
    await callback.answer("⏳ Preparing file...")
    with contextlib.suppress(Exception):
        await callback.edit_message_text("⬇️ <b>ᴘʀᴇᴘᴀʀɪɴɢ &amp; ᴜᴘʟᴏᴀᴅɪɴɢ ғɪʟᴇ...</b>", parse_mode=ParseMode.HTML)

    async with _SONG_DL_SEM:
        try:
            details, _ = await YouTube.track(vidid, videoid=True)
            raw_title = str(details.get("title") or vidid)[:90]
            fpath, _direct = await YouTube.download(vidid, None, videoid=vidid, video=is_video, title=raw_title)
        except Exception:
            fpath = None
            raw_title = vidid

        if not fpath or not os.path.isfile(fpath):
            with contextlib.suppress(Exception):
                await callback.edit_message_text("❌ <b>ᴅᴏᴡɴʟᴏᴀᴅ ғᴀɪʟᴇᴅ. ᴛʀʏ ᴀɢᴀɪɴ sʜᴏʀᴛʟʏ.</b>", parse_mode=ParseMode.HTML)
            return

        fsize = await asyncio.to_thread(os.path.getsize, fpath)
        max_b = config.TG_VIDEO_FILESIZE_LIMIT if is_video else config.TG_AUDIO_FILESIZE_LIMIT
        if fsize > max_b:
            with contextlib.suppress(Exception):
                await callback.edit_message_text("⚠️ <b>ғɪʟᴇ sɪᴢᴇ ᴇxᴄᴇᴇᴅs ᴛᴇʟᴇɢʀᴀᴍ ᴜᴘʟᴏᴀᴅ ʟɪᴍɪᴛ.</b>", parse_mode=ParseMode.HTML)
            if not is_path_pinned(fpath):
                with contextlib.suppress(OSError):
                    await asyncio.to_thread(os.remove, fpath)
            return

        cap = f"🎵 <code>{html.escape(raw_title)}</code>"
        try:
            if is_video:
                await callback.message.reply_video(video=fpath, caption=cap, parse_mode=ParseMode.HTML)
            else:
                await callback.message.reply_audio(audio=fpath, title=raw_title, caption=cap, parse_mode=ParseMode.HTML)
            with contextlib.suppress(Exception):
                await callback.message.delete()
        except Exception as exc:
            with contextlib.suppress(Exception):
                await callback.edit_message_text(
                    f"❌ <b>ᴜᴘʟᴏᴀᴅ ᴇʀʀᴏʀ :</b> <code>{html.escape(redact_secrets(str(exc))[:140])}</code>",
                    parse_mode=ParseMode.HTML,
                )
        finally:
            if not is_path_pinned(fpath):
                with contextlib.suppress(OSError):
                    await asyncio.to_thread(os.remove, fpath)


@app.on_message(filters.command(["artist", "singer"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_artist(_, message: Message, _lang):
    """Show an artist's top tracks with 1-tap Voice Chat Play buttons."""
    raw = (message.text or "").split(None, 1)
    artist = re.sub(r"\s+", " ", raw[1]).strip()[:64] if len(raw) > 1 else ""
    if len(artist) < 2:
        return await message.reply_text("🎤 <b>ᴜsᴀɢᴇ :</b> <code>/artist Arijit Singh</code>", parse_mode=ParseMode.HTML)

    status = await message.reply_text(f"🎤 <b>ʟᴏᴀᴅɪɴɢ ᴛᴏᴘ ʜɪᴛs ᴏғ {html.escape(artist)}...</b>", parse_mode=ParseMode.HTML)
    try:
        res = await asyncio.wait_for(VideosSearch(f"{artist} official top songs", limit=6).next(), timeout=10.0)
        items = [it for it in ((res or {}).get("result") or []) if isinstance(it, dict) and it.get("id")]
    except Exception:
        items = []

    if not items:
        return await status.edit_text("❌ <b>ɴᴏ ᴛʀᴀᴄᴋs ғᴏᴜɴᴅ ғᴏʀ ᴛʜɪs ᴀʀᴛɪsᴛ.</b>", parse_mode=ParseMode.HTML)

    lines = [f"🎤 <b>{html.escape(artist.upper())} — ᴛᴏᴘ ʜɪᴛs</b>\n"]
    for idx, it in enumerate(items[:6], 1):
        t = html.escape(str(it.get("title") or "Track")[:48])
        d = html.escape(str(it.get("duration") or "3:30"))
        lines.append(f"<code>{idx}.</code> {t} · <code>{d}</code>")

    top = items[0]
    uid = message.from_user.id if message.from_user else 0
    kb = InlineKeyboardMarkup(track_markup(_lang, str(top["id"]), uid, "g", "d"))
    await status.edit_text(
        "\n".join(lines) + f"\n\n<i>▶ ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ sᴛʀᴇᴀᴍ #{1} ɪɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ:</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )
