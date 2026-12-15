# Authored By Certified Coders © 2025
"""Smart Track Finder (/findsong, /identify): extracts media tags/ffprobe or lyric hints and builds playable buttons."""
import asyncio
import contextlib
import html
import json
import os
import re
import tempfile

import aiofiles
import aiohttp
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup, Message
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia import app
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import track_markup
import config
from config import BANNED_USERS

_CLEAN_FN_RE = re.compile(r"\.[a-z0-9]{2,5}$|[\[\]\(\)_]+", re.I)


async def _ffprobe_tags(path: str) -> str:
    proc = None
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
    except asyncio.TimeoutError:
        if proc is not None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
                await proc.wait()
        return ""
    except asyncio.CancelledError:
        if proc is not None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
                await proc.wait()
        raise
    except Exception:
        return ""


async def _audd_recognize(sample_path: str) -> str:
    """Optionally recognize hummed/recorded audio via AudD REST API if AUDD_API_TOKEN is set."""
    token = str(getattr(config, "AUDD_API_TOKEN", None) or "").strip()
    if not token or not os.path.isfile(sample_path):
        return ""
    clip_path = f"{sample_path}.clip.mp3"
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y", "-t", "10", "-i", sample_path, "-ac", "1", "-ar", "16000", "-b:a", "48k", clip_path,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(proc.communicate(), timeout=12.0)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
                await proc.wait()
            raise
        target_f = clip_path if (os.path.isfile(clip_path) and os.path.getsize(clip_path) > 512) else sample_path
        async with aiofiles.open(target_f, "rb") as fp:
            raw_bytes = await fp.read(5 * 1024 * 1024)
        session = await get_http_session()
        form = aiohttp.FormData()
        form.add_field("api_token", token)
        form.add_field("file", raw_bytes, filename="clip.mp3", content_type="audio/mpeg")
        async with session.post("https://api.audd.io/", data=form, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            data = await resp.json(content_type=None)
        res = (data or {}).get("result") if isinstance(data, dict) else None
        if isinstance(res, dict) and res.get("title"):
            artist = str(res.get("artist") or "").strip()
            title = str(res.get("title") or "").strip()
            return f"{artist} {title}".strip()
    except Exception:
        pass
    finally:
        with contextlib.suppress(OSError):
            if os.path.exists(clip_path):
                await asyncio.to_thread(os.remove, clip_path)
    return ""


@app.on_message(filters.command(["findsong", "identify", "voiceplay"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_findsong(_, message: Message, _lang):
    """Identify a song from voice notes, audio/video tags, or lyric hints and return Play buttons."""
    raw_cmd_txt = (message.text or message.caption or "").strip()
    query = raw_cmd_txt.split(None, 1)[1].strip() if len(message.command or []) > 1 and " " in raw_cmd_txt else ""
    reply = message.reply_to_message

    if not query and reply:
        aud = getattr(reply, "audio", None)
        voi = getattr(reply, "voice", None)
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

        if not query and (aud or voi or vid or doc):
            media_obj = aud or voi or vid or doc
            fsize = int(getattr(media_obj, "file_size", 0) or 0)
            if 0 < fsize <= 12 * 1024 * 1024:
                with tempfile.TemporaryDirectory(prefix="fs_") as tmp:
                    dl = await asyncio.wait_for(
                        app.download_media(reply, file_name=os.path.join(tmp, "sample.bin")),
                        timeout=20.0,
                    )
                    if dl and os.path.isfile(dl):
                        query = await _ffprobe_tags(dl)
                        if not query:
                            query = await _audd_recognize(dl)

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
