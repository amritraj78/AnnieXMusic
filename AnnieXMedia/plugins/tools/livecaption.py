# Authored By Certified Coders © 2025
"""Live Synced Lyrics Ticker (/livecaption [on|off]) synchronized with VC playback time."""
import asyncio
import contextlib
import html
import time
from typing import Dict, List

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait, MessageIdInvalid
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import get_track_elapsed_seconds
from AnnieXMedia.core.lyrics_utils import fetch_lyrics_data
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import (
    get_cmode,
    is_active_chat,
    is_autolyrics,
    is_clean_player,
    is_music_playing,
    set_autolyrics,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import seconds_to_min
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS

_ACTIVE_CAPTIONS: Dict[int, asyncio.Task] = {}
_LAST_AUTO_CAPTION_MSG: Dict[int, tuple[int, int]] = {}  # vc_cid -> (orig_cid, msg_id)
_MAX_CAPTION_SEC = 600.0


def stop_live_caption(vc_chat_id: int) -> bool:
    task = _ACTIVE_CAPTIONS.pop(vc_chat_id, None)
    if task and not task.done():
        task.cancel()
        return True
    return False


async def start_auto_live_caption_if_enabled(orig_chat_id: int, vc_cid: int, track: dict) -> None:
    """Silently start a synced live lyrics ticker when /autolyrics is ON and synced lines exist."""
    if orig_chat_id >= 0 or not isinstance(track, dict) or track.get("mystery"):
        return
    queued = str(track.get("file") or "")
    if "live_" in queued or "index_" in queued:
        return
    enabled = await is_autolyrics(orig_chat_id)
    if not enabled and vc_cid != orig_chat_id:
        enabled = await is_autolyrics(vc_cid)
    if not enabled:
        return

    raw_title = str(track.get("title") or "").strip()
    track_vidid = str(track.get("vidid") or "")
    dur_sec = int(track.get("seconds") or 0)
    dur_str = str(track.get("dur") or "0:00")
    if not raw_title or dur_sec <= 0:
        return

    lyr = await fetch_lyrics_data(raw_title, target_sec=dur_sec)
    if not lyr.get("ok") or not lyr.get("found") or not lyr.get("synced") or not lyr.get("lines"):
        return

    cur_q = db.get(vc_cid)
    if not cur_q or not isinstance(cur_q[0], dict) or not await is_active_chat(vc_cid):
        return
    if str(cur_q[0].get("vidid") or "") != track_vidid or str(cur_q[0].get("title") or "") != raw_title:
        return

    stop_live_caption(vc_cid)
    prev_ref = _LAST_AUTO_CAPTION_MSG.pop(vc_cid, None)
    if prev_ref and await is_clean_player(orig_chat_id):
        with contextlib.suppress(Exception):
            await app.delete_messages(prev_ref[0], prev_ref[1])

    lines = list(lyr["lines"])
    elapsed = get_track_elapsed_seconds(cur_q[0], is_playing=await is_music_playing(vc_cid))
    idx = _active_line_idx(lines, float(elapsed))
    try:
        msg = await app.send_message(
            orig_chat_id,
            _render_ticker_html(raw_title, lines, idx, elapsed, dur_str),
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        return
    if len(_LAST_AUTO_CAPTION_MSG) > 512:
        _LAST_AUTO_CAPTION_MSG.clear()
    _LAST_AUTO_CAPTION_MSG[vc_cid] = (orig_chat_id, msg.id)
    if len(_ACTIVE_CAPTIONS) > 256:
        for k in [key for key, t in _ACTIVE_CAPTIONS.items() if t.done()]:
            _ACTIVE_CAPTIONS.pop(k, None)
        if len(_ACTIVE_CAPTIONS) > 256:
            for k in list(_ACTIVE_CAPTIONS.keys())[:64]:
                stop_live_caption(k)
    _ACTIVE_CAPTIONS[vc_cid] = spawn_task(
        _caption_loop(vc_cid, msg, track_vidid, raw_title, dur_str, lines),
        name=f"livecap_{vc_cid}",
    )


def _active_line_idx(lines: List[dict], elapsed_sec: float) -> int:
    idx = -1
    for i, ln in enumerate(lines):
        if float(ln.get("time_sec") or 0) <= elapsed_sec + 0.5:
            idx = i
        else:
            break
    return idx


def _render_ticker_html(title: str, lines: List[dict], cur_idx: int, elapsed: int, dur_str: str) -> str:
    safe_title = html.escape(title[:46])
    prev_ln = html.escape(lines[cur_idx - 1]["text"]) if cur_idx > 0 else "· · ·"
    now_ln = html.escape(lines[cur_idx]["text"]) if 0 <= cur_idx < len(lines) else "♪ (Instrumental / Intro)"
    next_ln = html.escape(lines[cur_idx + 1]["text"]) if (cur_idx + 1) < len(lines) else "· · ·"
    ts = seconds_to_min(max(0, elapsed))
    return (
        f"🎙️ <b>ʟɪᴠᴇ ʟʏʀɪᴄs — {safe_title}</b> (<code>{ts} / {html.escape(dur_str)}</code>)\n\n"
        f"<i>{prev_ln}</i>\n"
        f"▶ <b>{now_ln}</b>\n"
        f"<i>{next_ln}</i>\n\n"
        "<i>Stop anytime with</i> <code>/livecaption off</code>"
    )


async def _caption_loop(vc_cid: int, msg: Message, track_vidid: str, track_title: str, dur_str: str, lines: List[dict]) -> None:
    started_at = time.monotonic()
    last_rendered_idx = -999
    try:
        while (time.monotonic() - started_at) < _MAX_CAPTION_SEC:
            q = db.get(vc_cid)
            if not q or not isinstance(q[0], dict) or not await is_active_chat(vc_cid):
                break
            cur = q[0]
            if str(cur.get("vidid") or "") != track_vidid or str(cur.get("title") or "") != track_title:
                break
            is_playing = await is_music_playing(vc_cid)
            if is_playing:
                elapsed = get_track_elapsed_seconds(cur, is_playing=True)
                idx = _active_line_idx(lines, float(elapsed))
                if idx != last_rendered_idx:
                    last_rendered_idx = idx
                    body = _render_ticker_html(track_title, lines, idx, elapsed, dur_str)
                    try:
                        await msg.edit_text(body, parse_mode=ParseMode.HTML)
                    except FloodWait as fw:
                        await asyncio.sleep(min(int(getattr(fw, "value", 3) or 3), 12))
                    except MessageIdInvalid:
                        break
                    except Exception:
                        pass
            await asyncio.sleep(3.0)
    except asyncio.CancelledError:
        raise
    finally:
        if _ACTIVE_CAPTIONS.get(vc_cid) is asyncio.current_task():
            _ACTIVE_CAPTIONS.pop(vc_cid, None)
        with contextlib.suppress(Exception):
            await msg.edit_text(
                f"🎙️ <b>ʟɪᴠᴇ ʟʏʀɪᴄs ᴇɴᴅᴇᴅ</b> — <code>{html.escape(track_title[:46])}</code>",
                parse_mode=ParseMode.HTML,
            )


@app.on_message(filters.command(["livecaption", "clivecaption", "lrc"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_livecaption(_, message: Message, _lang):
    """Toggle synced in-chat live lyrics ticker synchronized to active Voice Chat track."""
    cmd = (message.command[0] if message.command else "").lower()
    if cmd.startswith("c"):
        vc_cid = await get_cmode(message.chat.id)
        if vc_cid is None:
            return await message.reply_text(_lang["setting_7"], reply_markup=close_markup(_lang))
    else:
        vc_cid = message.chat.id

    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if arg in ("off", "stop", "0", "disable"):
        stopped = stop_live_caption(vc_cid)
        await set_autolyrics(message.chat.id, False)
        return await message.reply_text(
            "⏹️ <b>ʟɪᴠᴇ ʟʏʀɪᴄs ᴛɪᴄᴋᴇʀ &amp; ᴀᴜᴛᴏ-ʟʏʀɪᴄs ᴛᴜʀɴᴇᴅ ᴏғғ.</b>"
            if stopped
            else "ℹ️ <b>ᴀᴜᴛᴏ-ʟʏʀɪᴄs ᴅɪsᴀʙʟᴇᴅ.</b>",
            parse_mode=ParseMode.HTML,
        )
    if arg in ("on", "enable", "1", "yes"):
        await set_autolyrics(message.chat.id, True)

    if not await is_active_chat(vc_cid):
        return await message.reply_text(_lang["general_5"])
    playing = db.get(vc_cid)
    if not playing or not isinstance(playing[0], dict):
        return await message.reply_text(_lang["queue_2"])

    cur = playing[0]
    if cur.get("mystery"):
        return await message.reply_text(
            "❓ <b>ʟɪᴠᴇ ʟʏʀɪᴄs ᴀʀᴇ ʜɪᴅᴅᴇɴ ᴅᴜʀɪɴɢ ᴍʏsᴛᴇʀʏ ʀᴏᴜʟᴇᴛᴛᴇ!</b>",
            parse_mode=ParseMode.HTML,
        )

    raw_title = str(cur.get("title") or "")
    track_vidid = str(cur.get("vidid") or "")
    dur_sec = int(cur.get("seconds") or 0)
    dur_str = str(cur.get("dur") or "0:00")

    status = await message.reply_text("🎙️ <b>sʏɴᴄɪɴɢ ʟɪᴠᴇ ʟʏʀɪᴄs...</b>", parse_mode=ParseMode.HTML)
    lyr = await fetch_lyrics_data(raw_title, target_sec=dur_sec)
    if not lyr.get("ok") or not lyr.get("found") or not lyr.get("synced") or not lyr.get("lines"):
        return await status.edit_text(
            f"ℹ️ <b>ɴᴏ ᴛɪᴍᴇ-sʏɴᴄᴇᴅ ʟʏʀɪᴄs ғᴏᴜɴᴅ ғᴏʀ</b> <code>{html.escape(raw_title[:48])}</code>.\n"
            "<i>ᴛʀʏ <code>/lyrics</code> ᴏʀ ᴏᴘᴇɴ ᴍɪɴɪ ᴀᴘᴘ → ʟʏʀɪᴄs.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )

    stop_live_caption(vc_cid)
    lines = list(lyr["lines"])
    elapsed = get_track_elapsed_seconds(cur, is_playing=await is_music_playing(vc_cid))
    idx = _active_line_idx(lines, float(elapsed))
    with contextlib.suppress(Exception):
        await status.edit_text(
            _render_ticker_html(raw_title, lines, idx, elapsed, dur_str),
            parse_mode=ParseMode.HTML,
        )
    if len(_ACTIVE_CAPTIONS) > 256:
        for k in [key for key, t in _ACTIVE_CAPTIONS.items() if t.done()]:
            _ACTIVE_CAPTIONS.pop(k, None)
        if len(_ACTIVE_CAPTIONS) > 256:
            for k in list(_ACTIVE_CAPTIONS.keys())[:64]:
                stop_live_caption(k)
    _ACTIVE_CAPTIONS[vc_cid] = spawn_task(
        _caption_loop(vc_cid, status, track_vidid, raw_title, dur_str, lines),
        name=f"livecap_{vc_cid}",
    )
