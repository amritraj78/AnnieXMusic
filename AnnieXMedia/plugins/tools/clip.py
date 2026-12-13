# Authored By Certified Coders © 2025
"""MP3 Ringtone / Voice Clip Cutter (/clip [start] [seconds]) from active VC audio."""
import asyncio
import contextlib
import html
import os
import re
import shutil
import tempfile
import time
from typing import Dict

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
import config
from AnnieXMedia.core.call import StreamController, get_track_elapsed_seconds, resolve_track_source
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import get_cmode, is_active_chat, is_music_playing
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import seconds_to_min
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS

_CLIP_COOLDOWNS: Dict[int, float] = {}
_CLIP_COOLDOWN_SEC = 20.0
_CLIP_SEM = asyncio.Semaphore(2)


def parse_timestamp_seconds(raw: str) -> int | None:
    """Parse seconds from `45` or `1:25` or `01:02:03`."""
    tok = str(raw or "").strip()
    if not tok or not re.match(r"^\d+(?::\d{1,2}){0,2}$", tok):
        return None
    parts = [int(p) for p in tok.split(":")]
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


@app.on_message(filters.command(["clip", "ringtone", "cclip"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_clip_audio(_, message: Message, _lang):
    """Extract a 5-30s MP3 ringtone/clip from the currently playing VC song."""
    if not shutil.which("ffmpeg"):
        return await message.reply_text(
            "⚠️ <b>ғғᴍᴘᴇɢ ɪs ɴᴏᴛ ᴀᴠᴀɪʟᴀʙʟᴇ ᴏɴ ᴛʜɪs sᴇʀᴠᴇʀ ᴛᴏ ᴄᴜᴛ ᴀᴜᴅɪᴏ ᴄʟɪᴘs.</b>",
            parse_mode=ParseMode.HTML,
        )

    cmd = (message.command[0] if message.command else "").lower()
    if cmd == "cclip":
        vc_cid = await get_cmode(message.chat.id)
        if vc_cid is None:
            return await message.reply_text(_lang["setting_7"], reply_markup=close_markup(_lang))
    else:
        vc_cid = message.chat.id

    if not await is_active_chat(vc_cid):
        return await message.reply_text(_lang["general_5"])
    playing = db.get(vc_cid)
    if not playing or not isinstance(playing[0], dict):
        return await message.reply_text(_lang["queue_2"])

    cur = playing[0]
    if cur.get("mystery"):
        return await message.reply_text(
            "❓ <b>ᴀᴜᴅɪᴏ ᴄʟɪᴘs ᴀʀᴇ ʟᴏᴄᴋᴇᴅ ᴅᴜʀɪɴɢ ᴍʏsᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ!</b>",
            parse_mode=ParseMode.HTML,
        )

    queued = str(cur.get("file") or "")
    total_sec = int(cur.get("seconds") or 0)
    if total_sec <= 0 or "live_" in queued or "index_" in queued:
        return await message.reply_text(
            "⚠️ <b>ʟɪᴠᴇ sᴛʀᴇᴀᴍs ᴀɴᴅ ʀᴀᴡ ᴜʀʟs ᴄᴀɴɴᴏᴛ ʙᴇ ᴄʟɪᴘᴘᴇᴅ.</b>",
            parse_mode=ParseMode.HTML,
        )

    now = time.monotonic()
    last = _CLIP_COOLDOWNS.get(message.chat.id, 0.0)
    if (now - last) < _CLIP_COOLDOWN_SEC:
        wait_s = int(_CLIP_COOLDOWN_SEC - (now - last)) + 1
        return await message.reply_text(f"⏳ ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ <code>{wait_s}s</code> ʙᴇғᴏʀᴇ ᴄᴜᴛᴛɪɴɢ ᴀɴᴏᴛʜᴇʀ ᴄʟɪᴘ.", parse_mode=ParseMode.HTML)

    args = message.command[1:] if len(message.command or []) > 1 else []
    if not args:
        elapsed = get_track_elapsed_seconds(cur, is_playing=await is_music_playing(vc_cid))
        start_sec = max(0, elapsed - 5)
        clip_dur = 20
    else:
        parsed_start = parse_timestamp_seconds(args[0])
        if parsed_start is None:
            return await message.reply_text(
                "✂️ <b>ᴜsᴀɢᴇ :</b> <code>/clip [start_mm:ss] [seconds 5-30]</code>\n"
                "• <b>ᴇxᴀᴍᴘʟᴇ :</b> <code>/clip 0:45 20</code> (ᴏʀ <code>/clip</code> ғᴏʀ ʟᴀsᴛ 20s)",
                parse_mode=ParseMode.HTML,
            )
        start_sec = parsed_start
        clip_dur = 20
        if len(args) > 1:
            if not (args[1].isascii() and args[1].isdigit()):
                return await message.reply_text("❌ <b>ᴄʟɪᴘ ᴅᴜʀᴀᴛɪᴏɴ ᴍᴜsᴛ ʙᴇ ʙᴇᴛᴡᴇᴇɴ <code>5</code> ᴀɴᴅ <code>30</code> sᴇᴄᴏɴᴅs.</b>", parse_mode=ParseMode.HTML)
            clip_dur = max(5, min(30, int(args[1])))

    if start_sec >= max(1, total_sec - 2):
        return await message.reply_text(
            f"❌ <b>sᴛᴀʀᴛ ᴛɪᴍᴇ ᴇxᴄᴇᴇᴅs ᴛʀᴀᴄᴋ ʟᴇɴɢᴛʜ</b> (<code>{seconds_to_min(total_sec)}</code>).",
            parse_mode=ParseMode.HTML,
        )
    clip_dur = max(5, min(clip_dur, total_sec - start_sec))

    if len(_CLIP_COOLDOWNS) > 1024:
        _CLIP_COOLDOWNS.clear()
    _CLIP_COOLDOWNS[message.chat.id] = now

    status = await message.reply_text(
        f"✂️ <b>ᴄᴜᴛᴛɪɴɢ <code>{clip_dur}s</code> ᴄʟɪᴘ ғʀᴏᴍ <code>{seconds_to_min(start_sec)}</code>...</b>",
        parse_mode=ParseMode.HTML,
    )
    old_file = str(cur.get("file") or "")
    src, direct, _is_live = await resolve_track_source(dict(cur), is_video=False, prefer_download=True)
    if not src or str(src).startswith("-"):
        with contextlib.suppress(Exception):
            await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ʟᴏᴀᴅ sᴏᴜʀᴄᴇ ᴀᴜᴅɪᴏ ғᴏʀ ᴄʟɪᴘᴘɪɴɢ.</b>", parse_mode=ParseMode.HTML)
        return
    if direct:
        async with StreamController._lock_for(vc_cid):
            cur_q = db.get(vc_cid)
            if cur_q and cur_q[0] is cur:
                if old_file in config.autoclean:
                    with contextlib.suppress(ValueError):
                        config.autoclean.remove(old_file)
                cur_q[0]["file"] = src

    fd, tmp_path = tempfile.mkstemp(prefix="clip_", suffix=".mp3")
    os.close(fd)
    try:
        cmd_args = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            str(start_sec),
            "-t",
            str(clip_dur),
            "-i",
            src,
            "-vn",
            "-acodec",
            "libmp3lame",
            "-ab",
            "192k",
            tmp_path,
        ]
        async with _CLIP_SEM:
            proc = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                await asyncio.wait_for(proc.communicate(), timeout=45.0)
            except asyncio.TimeoutError:
                with contextlib.suppress(Exception):
                    proc.kill()
                    await proc.communicate()
                with contextlib.suppress(Exception):
                    await status.edit_text("⏰ <b>ᴄʟɪᴘ ᴄᴜᴛᴛɪɴɢ ᴛɪᴍᴇᴅ ᴏᴜᴛ.</b>", parse_mode=ParseMode.HTML)
                return
            except asyncio.CancelledError:
                with contextlib.suppress(Exception):
                    proc.kill()
                    await proc.wait()
                raise

        if proc.returncode != 0 or not os.path.isfile(tmp_path) or await asyncio.to_thread(os.path.getsize, tmp_path) < 1024:
            with contextlib.suppress(Exception):
                await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ᴇxᴛʀᴀᴄᴛ ᴀᴜᴅɪᴏ ᴄʟɪᴘ.</b>", parse_mode=ParseMode.HTML)
            return

        raw_title = str(cur.get("title") or "VC Clip")[:48]
        await message.reply_audio(
            audio=tmp_path,
            duration=clip_dur,
            title=f"{raw_title} ({seconds_to_min(start_sec)})",
            performer="AnnieXMusic Clip",
            caption=(
                f"✂️ <b>ʀɪɴɢᴛᴏɴᴇ / ᴄʟɪᴘ ʀᴇᴀᴅʏ!</b>\n"
                f"• <b>ᴛʀᴀᴄᴋ :</b> <code>{html.escape(raw_title)}</code>\n"
                f"• <b>ᴡɪɴᴅᴏᴡ :</b> <code>{seconds_to_min(start_sec)} → {seconds_to_min(start_sec + clip_dur)}</code> (<code>{clip_dur}s</code>)"
            ),
            parse_mode=ParseMode.HTML,
        )
        with contextlib.suppress(Exception):
            await status.delete()
    finally:
        if os.path.isfile(tmp_path):
            with contextlib.suppress(OSError):
                await asyncio.to_thread(os.remove, tmp_path)
