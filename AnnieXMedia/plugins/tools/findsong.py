# Authored By Certified Coders © 2025
"""Smart Track Finder (/findsong, /identify): extracts media tags/ffprobe or lyric hints and builds playable buttons."""
import asyncio
import contextlib
import html
import json
import os
import re
import tempfile

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup, Message
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia import app
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import track_markup
from config import BANNED_USERS

_CLEAN_FN_RE = re.compile(r"\.[a-z0-9]{2,5}$|[\[\]\(\)_]+", re.I)


async def _ffprobe_tags(path: str) -> str:
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=8.0)
        if proc.returncode != 0 or not out:
            return ""
        tags = (json.loads(out.decode("utf-8", errors="ignore")).get("format") or {}).get("tags") or {}
        title = str(tags.get("title") or tags.get("TITLE") or "").strip()
        artist = str(tags.get("artist") or tags.get("ARTIST") or tags.get("album_artist") or "").strip()
        return f"{artist} {title}".strip() if title else ""
    except Exception:
        return ""


@app.on_message(filters.command(["findsong", "identify"]) & ~BANNED_USERS)
@capture_err
@language
async def cmd_findsong(_, message: Message, _lang):
    """Identify a song from replied audio/video tags or lyric/query text and return Play buttons."""
    query = message.text.split(None, 1)[1].strip() if len(message.command or []) > 1 else ""
    reply = message.reply_to_message

    if not query and reply:
        aud = getattr(reply, "audio", None)
        vid = getattr(reply, "video", None)
        doc = getattr(reply, "document", None)
        if aud:
            t = str(getattr(aud, "title", "") or "").strip()
            p = str(getattr(aud, "performer", "") or "").strip()
            fn = str(getattr(aud, "file_name", "") or "").strip()
            if t:
                query = f"{p} {t}".strip()
            elif fn:
                query = _CLEAN_FN_RE.sub(" ", fn).strip()
        elif vid and getattr(vid, "file_name", None):
            query = _CLEAN_FN_RE.sub(" ", str(vid.file_name)).strip()
        elif doc and getattr(doc, "file_name", None):
            query = _CLEAN_FN_RE.sub(" ", str(doc.file_name)).strip()

        if not query and (aud or vid or doc):
            media_obj = aud or vid or doc
            fsize = int(getattr(media_obj, "file_size", 0) or 0)
            if 0 < fsize <= 12 * 1024 * 1024:
                with tempfile.TemporaryDirectory(prefix="fs_") as tmp:
                    dl = await asyncio.wait_for(
                        app.download_media(reply, file_name=os.path.join(tmp, "sample.bin")),
                        timeout=20.0,
                    )
                    if dl and os.path.isfile(dl):
                        query = await _ffprobe_tags(dl)

        if not query and getattr(reply, "text", None):
            query = str(reply.text).strip()[:100]
        elif not query and getattr(reply, "caption", None):
            query = str(reply.caption).strip()[:100]

    query = re.sub(r"\s+", " ", query or "").strip()[:100]
    if len(query) < 2:
        return await message.reply_text(
            "🔎 <b>ᴜsᴀɢᴇ :</b>\n"
            "• ʀᴇᴘʟʏ ᴛᴏ ᴀɴ ᴀᴜᴅɪᴏ/ᴠɪᴅᴇᴏ/ᴛᴇxᴛ ᴍᴇssᴀɢᴇ ᴡɪᴛʜ <code>/findsong</code>\n"
            "• ᴏʀ <code>/findsong &lt;lyrics snippet or song hint&gt;</code>",
            parse_mode=ParseMode.HTML,
        )

    status = await message.reply_text(
        f"🔎 <b>ᴍᴀᴛᴄʜɪɴɢ ᴛʀᴀᴄᴋ ғᴏʀ :</b> <code>{html.escape(query)}</code>...",
        parse_mode=ParseMode.HTML,
    )
    try:
        res = await asyncio.wait_for(VideosSearch(query, limit=3).next(), timeout=10.0)
        items = (res or {}).get("result") or []
    except Exception:
        items = []

    if not items:
        return await status.edit_text("❌ <b>ɴᴏ ᴍᴀᴛᴄʜɪɴɢ sᴏɴɢ ғᴏᴜɴᴅ.</b>", parse_mode=ParseMode.HTML)

    best = items[0]
    vidid = str(best.get("id") or "")
    title = str(best.get("title") or query)[:100]
    dur = str(best.get("duration") or "0:00")
    chan = str((best.get("channel") or {}).get("name") or "YouTube")
    uid = message.from_user.id if message.from_user else 0
    markup = InlineKeyboardMarkup(track_markup(_lang, vidid, uid, "g", "d"))
    await status.edit_text(
        "🎧 <b>ᴍᴀᴛᴄʜɪɴɢ sᴏɴɢ ғᴏᴜɴᴅ!</b>\n\n"
        f"• <b>ᴛɪᴛʟᴇ :</b> <code>{html.escape(title)}</code>\n"
        f"• <b>ᴀʀᴛɪsᴛ / ᴄʜᴀɴɴᴇʟ :</b> <code>{html.escape(chan)}</code>\n"
        f"• <b>ᴅᴜʀᴀᴛɪᴏɴ :</b> <code>{html.escape(dur)}</code>\n\n"
        "<i>ᴛᴀᴘ ᴀᴜᴅɪᴏ ᴏʀ ᴠɪᴅᴇᴏ ʙᴇʟᴏᴡ ᴛᴏ sᴛʀᴇᴀᴍ ɪɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ.</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=markup,
    )
