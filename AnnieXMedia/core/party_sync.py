# Authored By Certified Coders © 2025
"""Shared Phase-3 engine: Daily Quests, Group Playlists, Clean Filter, Mirror Parties, Scheduled Parties & AI DJ Voice."""
import asyncio
import contextlib
import hashlib
import html
import os
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

import config
from AnnieXMedia.core.dir import CACHE_DIR
from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.core.tasks import spawn_task
from pyrogram.enums import ParseMode
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.database import (
    get_blocked_words,
    is_active_chat,
    is_clean_mode,
)

log = LOGGER(__name__)

group_playlistsdb = mongodb.group_playlists
scheduled_partiesdb = mongodb.scheduled_parties
user_questsdb = mongodb.user_quests

_CLEAN_DEFAULT_WORDS = (
    "earrape",
    "10 hours",
    "10 hour",
    "10hr",
    "1 hour version",
    "whatsapp status",
)

# ── Cross-group Mirror Party links (host_chat_id -> set[partner_chat_id]) ──
_MIRROR_OUTBOUND: Dict[int, Set[int]] = {}
_MIRROR_INBOUND: Dict[int, int] = {}
_MIRROR_RUNNING: Set[int] = set()

# ── Welcome music cooldown (chat_id -> monotonic timestamp) ──
_WELCOME_COOLDOWN: Dict[int, float] = {}
_AUTODJ_COUNTERS: Dict[int, int] = {}
_LAST_PLAYER_MSG: Dict[int, int] = {}

QUEST_GOALS = {
    "play": {"label": "🎵 Play Tracks", "target": 3, "xp": 30},
    "vibe": {"label": "❤️ Vibe / Like Songs", "target": 2, "xp": 20},
    "quiz": {"label": "⚔️ Quiz / Song Battle", "target": 1, "xp": 40},
    "arcade": {"label": "🕹️ Neon Arcade Run", "target": 1, "xp": 30},
}


def rare_title_for_xp(xp: int) -> str:
    if xp >= 2500:
        return "👑 ᴀʀᴇɴᴀ sᴏᴠᴇʀᴇɪɢɴ"
    if xp >= 1000:
        return "🪩 ᴍɪᴅɴɪɢʜᴛ ᴅᴊ"
    if xp >= 350:
        return "🎧 ʙᴇᴀᴛ ᴇxᴘʟᴏʀᴇʀ"
    return "💿 ᴠɪɴʏʟ sᴛᴀʀᴛᴇʀ"


def _day_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


async def synth_dj_voice(text: str, voice: str = "en-IN-NeerjaExpressiveNeural") -> Optional[str]:
    """Synthesize a crisp short DJ/notification clip into cache/ via edge_tts."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()[:220]
    if not clean:
        return None
    digest = hashlib.sha1(f"{voice}:{clean}".encode("utf-8", errors="ignore")).hexdigest()[:16]
    out_path = os.path.join(CACHE_DIR, f"dj_{digest}.mp3")
    if os.path.isfile(out_path) and os.path.getsize(out_path) > 512:
        return out_path
    try:
        import edge_tts

        await asyncio.to_thread(os.makedirs, CACHE_DIR, exist_ok=True)
        part_path = f"{out_path}.{uuid.uuid4().hex[:8]}.part.mp3"
        comm = edge_tts.Communicate(text=clean, voice=voice)
        await asyncio.wait_for(comm.save(part_path), timeout=20.0)
        if os.path.isfile(part_path) and await asyncio.to_thread(os.path.getsize, part_path) > 512:
            await asyncio.to_thread(os.replace, part_path, out_path)
            return out_path
        with contextlib.suppress(OSError):
            await asyncio.to_thread(os.remove, part_path)
    except Exception as exc:
        log.debug(f"DJ voice synthesis skipped: {exc}")
    return None


async def is_track_blocked_for_chat(
    chat_id: int,
    title: str,
    duration_sec: int = 0,
) -> Optional[str]:
    """Return matching blocked keyword if track violates chat clean filter or artist blocklist."""
    low = str(title or "").lower()
    if not low and not duration_sec:
        return None
    clean_on, blocked = await asyncio.gather(
        is_clean_mode(chat_id),
        get_blocked_words(chat_id),
    )
    if duration_sec and int(duration_sec) > 7200 and clean_on:
        return "2+ hour loop"
    if not low:
        return None
    if clean_on:
        for pat in _CLEAN_DEFAULT_WORDS:
            if pat in low:
                return pat
    for word in blocked:
        if word and word in low:
            return word
    return None


# ── Group Collaborative Shared Playlist Helpers ──
async def get_group_playlist(chat_id: int) -> List[Dict[str, Any]]:
    try:
        doc = await group_playlistsdb.find_one({"chat_id": int(chat_id)})
        tracks = (doc or {}).get("tracks") or []
        return [t for t in tracks if isinstance(t, dict)][:100]
    except Exception:
        return []


async def add_to_group_playlist(chat_id: int, track: Dict[str, Any], added_by: str) -> tuple[bool, str]:
    vid = str(track.get("vidid") or "").strip()
    title = str(track.get("title") or "").strip()[:120]
    dur = str(track.get("dur") or track.get("duration") or "3:30")[:16]
    if not vid or not title:
        return False, "Missing track details."
    cur = await get_group_playlist(chat_id)
    if any(str(t.get("vidid") or "") == vid for t in cur):
        return False, "Already saved in this group's shared playlist."
    if len(cur) >= 100:
        return False, "Group playlist limit reached (max 100 tracks)."
    entry = {
        "vidid": vid,
        "title": title,
        "duration": dur,
        "added_by": str(added_by or "Member")[:48],
        "added_at": int(time.time()),
    }
    try:
        await group_playlistsdb.update_one(
            {"chat_id": int(chat_id)},
            {"$push": {"tracks": {"$each": [entry], "$slice": 100}}, "$set": {"updated_at": int(time.time())}},
            upsert=True,
        )
        return True, f"Added {title} to group playlist (#{len(cur) + 1})."
    except Exception as exc:
        return False, f"Database error: {str(exc)[:100]}"


async def remove_from_group_playlist(chat_id: int, pos_1based: int) -> tuple[bool, str]:
    cur = await get_group_playlist(chat_id)
    idx = pos_1based - 1
    if idx < 0 or idx >= len(cur):
        return False, "Track position not found."
    removed = cur.pop(idx)
    try:
        await group_playlistsdb.update_one(
            {"chat_id": int(chat_id)},
            {"$set": {"tracks": cur, "updated_at": int(time.time())}},
            upsert=True,
        )
        return True, f"Removed {removed.get('title', 'track')}."
    except Exception:
        return False, "Failed to update group playlist."


# ── Daily Quests & Bonus XP ──
async def record_quest_action(user_id: int, action: str, user_name: str = "Listener") -> Optional[Dict[str, Any]]:
    if not user_id or user_id <= 0 or action not in QUEST_GOALS:
        return None
    dk = _day_key()
    goal = QUEST_GOALS[action]
    try:
        doc = await user_questsdb.find_one_and_update(
            {"user_id": int(user_id), "day_key": dk},
            {
                "$inc": {f"counts.{action}": 1},
                "$set": {"name": str(user_name or "Listener")[:48], "updated_at": int(time.time())},
                "$setOnInsert": {"completed": [], "created_at": int(time.time())},
            },
            upsert=True,
            return_document=True,
        )
        counts = (doc or {}).get("counts") or {}
        done_list = list((doc or {}).get("completed") or [])
        if int(counts.get(action) or 0) >= goal["target"] and action not in done_list:
            res = await user_questsdb.update_one(
                {"user_id": int(user_id), "day_key": dk, "completed": {"$ne": action}},
                {"$addToSet": {"completed": action}},
            )
            if res.modified_count:
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core.charts import update_arcade_profile

                    await update_arcade_profile(int(user_id), user_name, "quest", goal["xp"])
                return {"completed_now": action, "xp": goal["xp"], "label": goal["label"]}
    except Exception:
        pass
    return None


def schedule_quest_action(user_id: int, action: str, user_name: str = "Listener") -> None:
    if not user_id or user_id <= 0:
        return
    with contextlib.suppress(RuntimeError):
        asyncio.get_running_loop()
        spawn_task(record_quest_action(user_id, action, user_name), name=f"quest_{action}_{user_id}")


async def get_user_quests(user_id: int) -> Dict[str, Any]:
    dk = _day_key()
    counts = {}
    completed = []
    if user_id > 0:
        with contextlib.suppress(Exception):
            doc = await user_questsdb.find_one({"user_id": int(user_id), "day_key": dk})
            if isinstance(doc, dict):
                counts = doc.get("counts") or {}
                completed = list(doc.get("completed") or [])
    items = []
    for key, spec in QUEST_GOALS.items():
        cur = min(int(counts.get(key) or 0), spec["target"])
        items.append(
            {
                "key": key,
                "label": spec["label"],
                "progress": cur,
                "target": spec["target"],
                "xp": spec["xp"],
                "done": key in completed or cur >= spec["target"],
            }
        )
    return {"day": dk, "items": items}


# ── Cross-Group Mirror Party Sync ──
def link_party(host_cid: int, partner_cid: int) -> tuple[bool, str]:
    if host_cid == partner_cid or host_cid >= 0 or partner_cid >= 0:
        return False, "Provide a valid different group Chat ID (-100...)."
    if len(_MIRROR_OUTBOUND) > 128:
        _MIRROR_OUTBOUND.clear()
        _MIRROR_INBOUND.clear()
    _MIRROR_OUTBOUND.setdefault(host_cid, set()).add(partner_cid)
    _MIRROR_INBOUND[partner_cid] = host_cid
    return True, f"Linked partner VC {partner_cid} to host {host_cid}."


def unlink_party(chat_id: int) -> int:
    count = 0
    if chat_id in _MIRROR_OUTBOUND:
        partners = _MIRROR_OUTBOUND.pop(chat_id, set())
        for p in partners:
            _MIRROR_INBOUND.pop(p, None)
            count += 1
    if chat_id in _MIRROR_INBOUND:
        h = _MIRROR_INBOUND.pop(chat_id)
        if h in _MIRROR_OUTBOUND:
            _MIRROR_OUTBOUND[h].discard(chat_id)
            if not _MIRROR_OUTBOUND[h]:
                _MIRROR_OUTBOUND.pop(h, None)
        count += 1
    return count


def get_party_status(chat_id: int) -> Dict[str, Any]:
    return {
        "hosting_to": sorted(_MIRROR_OUTBOUND.get(chat_id) or ()),
        "following_host": _MIRROR_INBOUND.get(chat_id),
    }


async def _mirror_to_partner(partner_cid: int, action: str, track: Optional[Dict[str, Any]] = None) -> None:
    if partner_cid in _MIRROR_RUNNING:
        return
    _MIRROR_RUNNING.add(partner_cid)
    try:
        from AnnieXMedia.core.call import StreamController, resolve_track_source
        from AnnieXMedia.utils.database import music_off, music_on
        from AnnieXMedia.utils.stream.queue import put_queue

        if action == "stop":
            await StreamController.stop_stream(partner_cid)
            return
        if action == "pause":
            await StreamController.pause_stream(partner_cid)
            await music_off(partner_cid)
            return
        if action == "resume":
            await StreamController.resume_stream(partner_cid)
            await music_on(partner_cid)
            return
        if action == "play" and isinstance(track, dict):
            src, _, _ = await resolve_track_source(track, is_video=False, prefer_download=True)
            if not src:
                return
            await StreamController.join_call(partner_cid, partner_cid, src, video=False)
            from AnnieXMedia.misc import db
            from AnnieXMedia.utils.stream.autoclear import auto_clean

            prior_q = list(db.get(partner_cid) or ())
            async with StreamController._lock_for(partner_cid):
                db[partner_cid] = []
                await put_queue(
                    partner_cid,
                    partner_cid,
                    src,
                    str(track.get("title") or "Party Sync Track"),
                    str(track.get("dur") or "3:30"),
                    "🎉 Party Sync",
                    str(track.get("vidid") or "sync"),
                    0,
                    "audio",
                    forceplay=True,
                    extra={"dedication": "🔗 Cross-Group Sync Party"},
                )
                if db.get(partner_cid) and isinstance(db[partner_cid][0], dict):
                    db[partner_cid][0]["played_started_at"] = time.time()
            for old in prior_q:
                with contextlib.suppress(Exception):
                    await auto_clean(old)
    except Exception as exc:
        log.debug(f"Party mirror '{action}' skipped for {partner_cid}: {exc}")
    finally:
        _MIRROR_RUNNING.discard(partner_cid)


def schedule_mirror_event(host_cid: int, action: str, track: Optional[Dict[str, Any]] = None) -> None:
    partners = list(_MIRROR_OUTBOUND.get(host_cid) or ())
    if not partners or host_cid in _MIRROR_RUNNING:
        return
    snap = dict(track) if isinstance(track, dict) else None
    with contextlib.suppress(RuntimeError):
        asyncio.get_running_loop()
        for p in partners[:5]:
            spawn_task(_mirror_to_partner(p, action, snap), name=f"mirror_{action}_{p}")


# ── Scheduled Listening Parties & Welcome Shoutout ──
async def run_scheduled_parties_tick() -> int:
    """Fire any scheduled listening parties whose trigger_at <= now."""
    now = int(time.time())
    fired = 0
    try:
        cursor = scheduled_partiesdb.find({"trigger_at": {"$lte": now}}).limit(5)
        due = await cursor.to_list(length=5)
    except Exception:
        return 0
    for doc in due:
        cid = int(doc.get("chat_id") or 0)
        q = str(doc.get("query") or "").strip()
        by_name = str(doc.get("creator_name") or "Host")
        with contextlib.suppress(Exception):
            await scheduled_partiesdb.delete_one({"_id": doc["_id"]})
        if cid < 0 and q:
            spawn_task(_execute_scheduled_party(cid, q, by_name), name=f"party_fire_{cid}")
            fired += 1
    return fired


async def _execute_scheduled_party(chat_id: int, query: str, creator_name: str) -> None:
    try:
        from AnnieXMedia import YouTube, app
        from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
        from AnnieXMedia.utils.database import get_lang
        from AnnieXMedia.utils.stream.stream import stream
        from strings import get_string

        ok, _err = await ensure_assistant_in_chat(chat_id)
        if not ok:
            return
        _ = get_string(await get_lang(chat_id))
        details, _vid = await YouTube.track(query)
        msg = await app.send_message(
            chat_id,
            f"🎉 <b>sᴄʜᴇᴅᴜʟᴇᴅ ʟɪsᴛᴇɴɪɴɢ ᴘᴀʀᴛʏ sᴛᴀʀᴛɪɴɢ!</b>\n• <b>ʜᴏsᴛ :</b> {html.escape(creator_name)}\n• <b>ᴛʀᴀᴄᴋ :</b> <code>{html.escape(str(details.get('title') or query)[:50])}</code>",
            parse_mode=ParseMode.HTML,
        )
        await stream(
            _,
            msg,
            0,
            details,
            chat_id,
            f"🎉 {creator_name}",
            chat_id,
            video=False,
            streamtype="youtube",
            extra={"dedication": f"🥳 Scheduled Party by {html.escape(creator_name)}"},
        )
    except Exception as exc:
        log.debug(f"Scheduled party failed for {chat_id}: {exc}")


async def trigger_welcome_shoutout(chat_id: int, member_name: str) -> None:
    """Rate-limited VC DJ greeting when a member joins a group with active VC & /welcomesong on."""
    now = time.monotonic()
    if (now - _WELCOME_COOLDOWN.get(chat_id, 0.0)) < 120.0:
        return
    if not await is_active_chat(chat_id):
        return
    from AnnieXMedia.utils.database import is_welcome_song

    if not await is_welcome_song(chat_id):
        return
    if len(_WELCOME_COOLDOWN) > 512:
        _WELCOME_COOLDOWN.clear()
    _WELCOME_COOLDOWN[chat_id] = now

    from AnnieXMedia import app

    safe_n = re.sub(r"[^a-zA-Z0-9\s]", "", str(member_name or "friend"))[:24] or "friend"
    with contextlib.suppress(Exception):
        await app.send_message(
            chat_id,
            f"🎶 <b>ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ ᴛʜᴇ ᴍᴜsɪᴄ ʟᴏᴜɴɢᴇ, {html.escape(safe_n)}!</b> ᴊᴏɪɴ ᴛʜᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ!",
            parse_mode=ParseMode.HTML,
        )


async def maybe_queue_autodj_bump(chat_id: int, next_title: str, requester: str) -> None:
    """Every 3rd track when /autodj is ON, send a crisp Edge-TTS voice DJ intro note into chat."""
    from AnnieXMedia.utils.database import is_autodj

    if not await is_autodj(chat_id):
        return
    cnt = _AUTODJ_COUNTERS.get(chat_id, 0) + 1
    if len(_AUTODJ_COUNTERS) > 512:
        _AUTODJ_COUNTERS.clear()
    _AUTODJ_COUNTERS[chat_id] = cnt
    if cnt % 3 != 0:
        return
    clean_t = re.sub(r"[^\w\s]", "", str(next_title or "this track"))[:45]
    clean_r = re.sub(r"<[^>]+>", "", str(requester or "the group"))[:24]
    clip = await synth_dj_voice(f"Up next on Annie X Radio: {clean_t}, requested by {clean_r}!")
    if clip and os.path.isfile(clip):
        from AnnieXMedia import app

        with contextlib.suppress(Exception):
            await app.send_voice(
                chat_id,
                voice=clip,
                caption=f"🎙️ <b>ᴀɪ ᴅᴊ :</b> ɴᴏᴡ ꜱᴘɪɴɴɪɴɢ {html.escape(clean_t)}",
                parse_mode=ParseMode.HTML,
            )


async def register_and_clean_previous_card(chat_id: int, new_msg) -> None:
    """When /cleanplayer is enabled, delete previous Now Playing bot message cleanly."""
    new_id = getattr(new_msg, "id", None)
    if not new_id:
        return
    prev_id = _LAST_PLAYER_MSG.get(chat_id)
    if len(_LAST_PLAYER_MSG) > 1024:
        _LAST_PLAYER_MSG.clear()
    _LAST_PLAYER_MSG[chat_id] = int(new_id)
    if prev_id and prev_id != int(new_id):
        from AnnieXMedia.utils.database import is_clean_player

        if await is_clean_player(chat_id):
            from AnnieXMedia import app

            with contextlib.suppress(Exception):
                await app.delete_messages(chat_id, prev_id)
