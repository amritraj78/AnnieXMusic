# Authored By Certified Coders © 2025
"""Persistent Voice Chat queue snapshots (crash/restart auto-resume) and Sleep Timers."""
import asyncio
import contextlib
import html
import os
import re
import time
from typing import Any, Dict, List

from pyrogram.enums import ParseMode

import config
from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.misc import db

_log = LOGGER(__name__)
vc_statedb = mongodb.vc_state

_SNAPSHOT_MAX_AGE_SEC = 1800
_DEBOUNCE_SEC = 10.0
_TIME_STR_RE = re.compile(r"^\d{1,3}(?::\d{2}){1,3}$")

_last_save_ts: Dict[int, float] = {}
_sleep_deadlines: Dict[int, float] = {}
_sleep_stopping: set[int] = set()
_snap_locks: Dict[int, asyncio.Lock] = {}


def _snap_lock(chat_id: int) -> asyncio.Lock:
    lk = _snap_locks.get(chat_id)
    if lk is None:
        if len(_snap_locks) > 1024:
            for k in [k for k, v in list(_snap_locks.items()) if not v.locked()][:256]:
                _snap_locks.pop(k, None)
        lk = asyncio.Lock()
        _snap_locks[chat_id] = lk
    return lk


def set_sleep_timer(chat_id: int, minutes: int) -> int:
    """Set sleep timer in minutes for `chat_id` (`<=0` cancels). Returns remaining seconds."""
    if minutes <= 0:
        _sleep_deadlines.pop(chat_id, None)
        return 0
    capped = min(int(minutes), 360)
    _sleep_deadlines[chat_id] = time.time() + capped * 60
    return capped * 60


def clear_sleep_timer(chat_id: int) -> None:
    _sleep_deadlines.pop(chat_id, None)
    _sleep_stopping.discard(chat_id)


def get_sleep_remaining(chat_id: int) -> int:
    deadline = _sleep_deadlines.get(chat_id)
    if not deadline:
        return 0
    rem = int(deadline - time.time())
    if rem <= 0:
        return 0
    return rem


async def _expire_sleep_chat(chat_id: int) -> None:
    try:
        from AnnieXMedia import app
        from AnnieXMedia.core.call import StreamController

        await StreamController.stop_stream(chat_id)
        try:
            from pyrogram.enums import ParseMode

            await app.send_message(
                chat_id,
                "🌙 <b>ꜱʟᴇᴇᴘ ᴛɪᴍᴇʀ ᴇɴᴅᴇᴅ</b> — ᴘʟᴀʏʙᴀᴄᴋ ꜱᴛᴏᴘᴘᴇᴅ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ.",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
    except Exception as exc:
        _log.warning(f"Sleep timer stop failed for {chat_id}: {redact_secrets(str(exc))[:160]}")
    finally:
        _sleep_stopping.discard(chat_id)


def check_sleep_timers() -> None:
    """Trigger stop for any chat whose sleep timer deadline has elapsed."""
    now = time.time()
    for cid, deadline in list(_sleep_deadlines.items()):
        if now >= deadline and cid not in _sleep_stopping:
            _sleep_deadlines.pop(cid, None)
            _sleep_stopping.add(cid)
            spawn_task(_expire_sleep_chat(cid), name=f"sleep_stop_{cid}")


def _serialize_queue_items(items: list) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for entry in (items or [])[:25]:
        if not isinstance(entry, dict):
            continue
        vidid = str(entry.get("vidid") or "")
        # Only snapshot tracks we can cleanly re-resolve after restart
        f_val = str(entry.get("file") or "")
        if not vidid and not f_val:
            continue
        out.append(
            {
                "title": str(entry.get("title") or "Track")[:120],
                "dur": str(entry.get("dur") or "0:00")[:24],
                "streamtype": str(entry.get("streamtype") or "audio")[:16],
                "by": str(entry.get("by") or "User")[:180],
                "user_id": entry.get("user_id") or 0,
                "chat_id": int(entry.get("chat_id") or 0),
                "file": f_val,
                "vidid": vidid,
                "seconds": int(entry.get("seconds") or 0),
                "played": int(entry.get("played") or 0),
                "is_autoplay": bool(entry.get("is_autoplay", False)),
            }
        )
    return out


async def save_vc_snapshot(chat_id: int) -> None:
    """Persist active chat queue & current playback position to MongoDB."""
    async with _snap_lock(chat_id):
        items = db.get(chat_id)
        if not items or not isinstance(items, list):
            return
        serialized = _serialize_queue_items(items)
        if not serialized:
            return
        now = time.time()
        _last_save_ts[chat_id] = now
        try:
            from AnnieXMedia.core.call import get_audio_settings

            fx_state = get_audio_settings(chat_id)
            await vc_statedb.update_one(
                {"chat_id": int(chat_id)},
                {
                    "$set": {
                        "chat_id": int(chat_id),
                        "tracks": serialized,
                        "fx": fx_state.get("fx", "normal"),
                        "volume": int(fx_state.get("volume", 100)),
                        "speed": float(fx_state.get("speed", 1.0)),
                        "updated_at": int(now),
                    }
                },
                upsert=True,
            )
        except Exception:
            pass


def schedule_snapshot_save(chat_id: int, force: bool = False) -> None:
    """Debounced background save of active VC state so seeker loop stays non-blocking."""
    now = time.time()
    if not force and (now - _last_save_ts.get(chat_id, 0.0)) < _DEBOUNCE_SEC:
        return
    _last_save_ts[chat_id] = now
    try:
        spawn_task(save_vc_snapshot(chat_id), name=f"vc_snap_{chat_id}")
    except RuntimeError:
        pass


async def clear_vc_snapshot(chat_id: int) -> None:
    async with _snap_lock(chat_id):
        _last_save_ts.pop(chat_id, None)
        try:
            await vc_statedb.delete_one({"chat_id": int(chat_id)})
        except Exception:
            pass


async def restore_vc_sessions() -> int:
    """Restore recent active voice chat queues cleanly after a bot restart/redeploy."""
    now = int(time.time())
    cutoff = now - _SNAPSHOT_MAX_AGE_SEC
    restored = 0

    try:
        # Remove expired snapshots cleanly
        await vc_statedb.delete_many({"updated_at": {"$lt": cutoff}})
        docs = await vc_statedb.find({"updated_at": {"$gte": cutoff}}).to_list(length=25)
    except Exception:
        return 0

    if not docs:
        return 0

    from AnnieXMedia import YouTube, app
    from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
    from AnnieXMedia.core.call import StreamController, chat_audio_fx
    from AnnieXMedia.core.track_cache import is_valid_vidid
    from AnnieXMedia.utils.database import is_active_chat
    from AnnieXMedia.utils.formatters import seconds_to_min

    async def _restore_one(doc: Dict[str, Any]) -> int:
        chat_id = int(doc.get("chat_id") or 0)
        tracks = list(doc.get("tracks") or [])
        if not chat_id or not tracks:
            return 0
        if await is_active_chat(chat_id):
            return 0

        cur = tracks[0]
        if not isinstance(cur, dict):
            return 0

        original_chat_id = int(cur.get("chat_id") or chat_id)
        vidid = str(cur.get("vidid") or "")
        is_video = str(cur.get("streamtype") or "audio") == "video"
        f_path = str(cur.get("file") or "")

        try:
            ok_ass, _ = await ensure_assistant_in_chat(chat_id)
            if not ok_ass:
                await clear_vc_snapshot(chat_id)
                return 0

            # Resolve playable file path safely (do NOT reuse stale http(s) URLs when valid vidid can refresh)
            resolved_path = ""
            if f_path and not f_path.startswith(("vid_", "live_", "index_")):
                if f_path.startswith(("http://", "https://")):
                    if not is_valid_vidid(vidid):
                        resolved_path = f_path
                elif os.path.exists(f_path):
                    resolved_path = f_path
            if not resolved_path and is_valid_vidid(vidid):
                dl_path, _ = await YouTube.download(
                    vidid, None, video=is_video, videoid=vidid, title=str(cur.get("title") or "")
                )
                if dl_path:
                    resolved_path = dl_path

            if not resolved_path:
                await clear_vc_snapshot(chat_id)
                return 0

            fx_name = str(doc.get("fx") or "normal")
            vol_val = int(doc.get("volume") or 100)
            spd_val = float(doc.get("speed") or 1.0)
            if fx_name != "normal" or vol_val != 100 or spd_val != 1.0:
                chat_audio_fx[chat_id] = {
                    "fx": fx_name,
                    "volume": max(10, min(200, vol_val)),
                    "speed": max(0.5, min(2.0, spd_val)),
                }

            cur["file"] = resolved_path
            if not resolved_path.startswith(("http://", "https://")) and resolved_path not in config.autoclean:
                config.autoclean.append(resolved_path)
            for nxt in tracks[1:]:
                if isinstance(nxt, dict):
                    nf = str(nxt.get("file") or "")
                    nv = str(nxt.get("vidid") or "")
                    if nf and not nf.startswith(("vid_", "live_", "index_", "http://", "https://")) and not os.path.exists(nf) and is_valid_vidid(nv):
                        nxt["file"] = f"vid_{nv}"

            played_sec = int(cur.get("played") or 0)
            dur_sec = int(cur.get("seconds") or 0)
            resume_ffmpeg = None
            if 10 < played_sec < max(dur_sec - 8, 0):
                ss_str = seconds_to_min(played_sec)
                dur_str = seconds_to_min(dur_sec) if dur_sec > 0 else str(cur.get("dur") or "")
                if _TIME_STR_RE.match(ss_str) and _TIME_STR_RE.match(dur_str):
                    resume_ffmpeg = f"-ss {ss_str} -to {dur_str}"

            async with StreamController._lock_for(chat_id):
                if await is_active_chat(chat_id):
                    return 0
                db[chat_id] = tracks
            try:
                await StreamController.join_call(
                    chat_id,
                    original_chat_id,
                    resolved_path,
                    video=is_video,
                    ffmpeg_params=resume_ffmpeg,
                )
            except Exception:
                async with StreamController._lock_for(chat_id):
                    if db.get(chat_id) is tracks:
                        db.pop(chat_id, None)
                raise
            async with StreamController._lock_for(chat_id):
                if db.get(chat_id) is tracks and db[chat_id]:
                    db[chat_id][0]["played"] = played_sec if resume_ffmpeg else 0
                    db[chat_id][0]["played_started_at"] = time.time()

            try:
                safe_title = html.escape(str(cur.get("title") or "Track")[:48])
                await app.send_message(
                    original_chat_id,
                    f"♻️ <b>ᴀᴜᴛᴏ-ʀᴇsᴜᴍᴇᴅ ᴘʟᴀʏʙᴀᴄᴋ :</b> <code>{safe_title}</code>",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass
            return 1
        except Exception as exc:
            _log.info(f"Skipped VC resume for {chat_id}: {redact_secrets(str(exc))[:140]}")
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.self_heal import report_and_heal_error

                report_and_heal_error(exc, source="vc_restore", chat_id=chat_id)
            if "No such file" in str(exc) or "Invalid" in str(exc):
                await clear_vc_snapshot(chat_id)
            return 0

    sem = asyncio.Semaphore(3)

    async def _bounded_restore(d: Dict[str, Any]) -> int:
        async with sem:
            return await _restore_one(d)

    results = await asyncio.gather(*(_bounded_restore(d) for d in docs), return_exceptions=True)
    return sum(r for r in results if isinstance(r, int))
