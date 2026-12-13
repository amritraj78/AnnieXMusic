# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import json
import platform
import random
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote

from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import InlineKeyboardMarkup
from youtubesearchpython.aio import VideosSearch

import config
from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.core.call import (
    AUDIO_FX_FILTERS,
    StreamController,
    get_audio_settings,
    resolve_track_source,
)
from AnnieXMedia.core.dir import prune_storage_cache
from AnnieXMedia.core.lyrics_utils import _LYRICS_CACHE, fetch_lyrics_data
from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.core.prefetch import clean_song_title, schedule_prefetch_next
from AnnieXMedia.core.self_heal import (
    _read_container_metrics,
    get_health_snapshot,
    report_and_heal_error,
    run_heal_cycle,
)
from AnnieXMedia.core.tasks import active_task_count
from AnnieXMedia.core.track_cache import stats as cache_stats, track_cachedb
from AnnieXMedia.core.vc_state import get_sleep_remaining, schedule_snapshot_save, set_sleep_timer
from AnnieXMedia.core.webapp_auth import verify_game_launch, verify_telegram_init_data
from AnnieXMedia.misc import SUDOERS, _boot_, db
from AnnieXMedia.platforms.Youtube import clear_youtube_caches
from AnnieXMedia.utils.database import (
    autoplay_off,
    autoplay_on,
    disable_247,
    enable_247,
    get_247_count,
    get_active_chats,
    get_authuser_names,
    get_fairqueue_limit,
    get_lang,
    get_loop,
    get_playtype,
    get_video_quality,
    group_assistant,
    is_247,
    is_active_chat,
    is_autodj,
    is_autolevel,
    is_autolyrics,
    is_autoplay,
    is_autotrim,
    is_banned_user,
    is_clean_mode,
    is_clean_player,
    is_gbanned_user,
    is_maintenance,
    is_music_playing,
    is_nonadmin_chat,
    is_request_mode,
    is_welcome_song,
    music_off,
    music_on,
    set_all_chat_auto,
    set_autodj,
    set_autolyrics,
    set_clean_mode,
    set_clean_player,
    set_loop,
    set_welcome_song,
)
from AnnieXMedia.utils.downloader import get_yt_bot_cooldown_sec, waterfall_stats
from AnnieXMedia.utils.formatters import int_to_alpha, seconds_to_min
from AnnieXMedia.utils.inline import aq_markup, stream_markup
from AnnieXMedia.utils.security import fetch_url_limited, is_safe_http_url, redact_secrets
from AnnieXMedia.utils.stream.autoclear import auto_clean
from AnnieXMedia.utils.stream.queue import check_queue_constraints, put_queue
from AnnieXMedia.utils.thumbnails import get_thumb
from config import BANNED_USERS, time_to_seconds
from strings import get_string

_YOUTUBE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")
_DURATION_RE = re.compile(r"^\d{1,3}(?::\d{2}){1,3}$")


async def _is_user_banned(uid: int) -> bool:
    if not uid:
        return False
    if uid in BANNED_USERS:
        return True
    b_res, g_res = await asyncio.gather(
        is_banned_user(uid),
        is_gbanned_user(uid),
        return_exceptions=True,
    )
    return bool((b_res is True) or (g_res is True))
playlistsdb = mongodb.user_playlists
_RATE_BUCKETS: Dict[Tuple[Any, str], List[float]] = {}
_CHAT_ACCESS_CACHE: Dict[Tuple[int, int], Tuple[float, Tuple[bool, bool, str]]] = {}
_COUNTS_CACHE: Dict[str, Any] = {"ts": 0.0, "users": 0, "chats": 0, "cached": 0}
_CHAT_TITLES_CACHE: Dict[int, Tuple[float, str]] = {}
_PLAY_LOCKS: Dict[int, asyncio.Lock] = {}
_PL_LOCKS: Dict[int, asyncio.Lock] = {}


def _play_lock_for(chat_id: int) -> asyncio.Lock:
    if len(_PLAY_LOCKS) > 1024:
        for k in list(_PLAY_LOCKS.keys()):
            if not _PLAY_LOCKS[k].locked():
                _PLAY_LOCKS.pop(k, None)
    return _PLAY_LOCKS.setdefault(chat_id, asyncio.Lock())


def _pl_lock_for(uid: int) -> asyncio.Lock:
    if len(_PL_LOCKS) > 1024:
        for k in list(_PL_LOCKS.keys()):
            if not _PL_LOCKS[k].locked():
                _PL_LOCKS.pop(k, None)
    return _PL_LOCKS.setdefault(uid, asyncio.Lock())


def _parse_toggle_target(val: Any, cur: bool) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        s = val.strip().lower()
        if s in ("1", "true", "on", "yes", "enable"):
            return True
        if s in ("0", "false", "off", "no", "disable"):
            return False
    return not cur


def _check_rate_limit(subject: Any, bucket: str, limit: int, window_sec: float = 60.0) -> bool:
    """Return True if the request is within the per-subject sliding window quota."""
    now = time.monotonic()
    key = (str(subject), bucket)
    if len(_RATE_BUCKETS) > 2048:
        cutoff = now - 120.0
        for k in list(_RATE_BUCKETS.keys()):
            if not _RATE_BUCKETS[k] or _RATE_BUCKETS[k][-1] < cutoff:
                _RATE_BUCKETS.pop(k, None)
        while len(_RATE_BUCKETS) > 1536:
            _RATE_BUCKETS.pop(next(iter(_RATE_BUCKETS)), None)
    hits = [ts for ts in _RATE_BUCKETS.get(key, ()) if (now - ts) < window_sec]
    if len(hits) >= limit:
        _RATE_BUCKETS[key] = hits
        return False
    hits.append(now)
    _RATE_BUCKETS[key] = hits
    return True

GAME_LABELS: Dict[str, str] = {
    "beats": "Beat Tiles",
    "snake": "Neon Snake",
    "flappy": "Flappy Beat",
    "breaker": "Brick Breaker",
    "g2048": "2048 Neon",
    "memory": "Memory Beat",
    "tictactoe": "Tic-Tac-Toe Neon",
    "ludo": "Ludo Neon",
    "chess": "Chess Neon",
    "shooter": "Space Shooter",
    "tetris": "Neon Tetris",
    "stack": "Stack Tower",
    "wordle": "Wordle Neon",
}
game_scoresdb = mongodb.game_scores
_bot_ready = lambda: bool(getattr(app, "id", 0))


def _display_name(user: Dict[str, Any]) -> str:
    first = str(user.get("first_name") or "").strip()
    last = str(user.get("last_name") or "").strip()
    name = f"{first} {last}".strip()
    if name:
        return name[:48]
    uname = str(user.get("username") or "").strip()
    return f"@{uname}" if uname else f"Player {user.get('id', '')}"


def _auth_user(headers: Dict[str, str]) -> Optional[Dict[str, Any]]:
    init_data = headers.get("x-telegram-init-data", "") or headers.get("authorization", "")
    if init_data.lower().startswith("tma "):
        init_data = init_data[4:].strip()
    return verify_telegram_init_data(init_data)


async def _is_chat_admin(chat_id: int, user_id: int) -> Tuple[bool, bool, str]:
    """Return (is_member, can_control, chat_title) with short TTL cache to prevent RPC floods."""
    now = time.monotonic()
    ckey = (int(chat_id), int(user_id))
    cached = _CHAT_ACCESS_CACHE.get(ckey)
    if cached and (now - cached[0]) < 20.0:
        return cached[1]

    is_sudo = user_id == config.OWNER_ID or user_id in SUDOERS
    cached_title = _CHAT_TITLES_CACHE.get(int(chat_id))
    title = cached_title[1] if (cached_title and (now - cached_title[0]) < 300.0) else f"Chat {chat_id}"
    if not _bot_ready():
        return is_sudo, is_sudo, title

    if not cached_title or (now - cached_title[0]) >= 300.0:
        try:
            chat = await app.get_chat(chat_id)
            if getattr(chat, "title", None):
                title = str(chat.title)
                if len(_CHAT_TITLES_CACHE) > 2048:
                    _CHAT_TITLES_CACHE.clear()
                _CHAT_TITLES_CACHE[int(chat_id)] = (now, title)
        except Exception:
            pass

    try:
        member = await app.get_chat_member(chat_id, user_id)
    except Exception:
        if not is_sudo:
            res = (False, False, title)
            if len(_CHAT_ACCESS_CACHE) > 2048:
                _CHAT_ACCESS_CACHE.clear()
            _CHAT_ACCESS_CACHE[ckey] = (now, res)
            return res
        return True, True, title

    if (
        member.status in (ChatMemberStatus.BANNED, ChatMemberStatus.LEFT)
        or (
            member.status == ChatMemberStatus.RESTRICTED
            and getattr(member, "is_member", True) is False
        )
    ):
        res = (False, False, title)
    elif is_sudo or member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
        res = (True, True, title)
    elif await is_nonadmin_chat(chat_id):
        res = (True, True, title)
    else:
        token = await int_to_alpha(user_id)
        res = (True, token in await get_authuser_names(chat_id), title)

    if len(_CHAT_ACCESS_CACHE) > 2048:
        _CHAT_ACCESS_CACHE.clear()
    _CHAT_ACCESS_CACHE[ckey] = (now, res)
    return res


async def get_leaderboard_data(
    game: str = "beats", limit: int = 15, user_id: Optional[int] = None
) -> Dict[str, Any]:
    g = game if game in GAME_LABELS else "beats"
    limit = max(1, min(int(limit), 50))
    async def _fetch_top() -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        cursor = game_scoresdb.find({"game": g}).sort([("score", -1), ("updated_at", 1)]).limit(limit)
        i = 0
        async for doc in cursor:
            i += 1
            rows.append(
                {
                    "rank": i,
                    "user_id": int(doc.get("user_id") or 0),
                    "name": str(doc.get("name") or "Player")[:40],
                    "username": str(doc.get("username") or ""),
                    "score": int(doc.get("score") or 0),
                }
            )
        return rows

    async def _fetch_personal() -> Optional[Dict[str, Any]]:
        if not user_id:
            return None
        my_doc = await game_scoresdb.find_one({"user_id": user_id, "game": g})
        if not my_doc:
            return None
        my_score = int(my_doc.get("score") or 0)
        higher = await game_scoresdb.count_documents({"game": g, "score": {"$gt": my_score}})
        return {"score": my_score, "rank": higher + 1}

    top_rows, personal = await asyncio.gather(_fetch_top(), _fetch_personal())

    return {
        "game": g,
        "label": GAME_LABELS[g],
        "scores": top_rows,
        "personal": personal,
    }


def _serialize_track(item: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(item, dict):
        return {
            "title": "Unknown",
            "duration": "0:00",
            "played": "00:00",
            "played_sec": 0,
            "total_sec": 0,
            "by": "User",
            "vidid": "",
            "streamtype": "audio",
        }
    raw_by = html.unescape(re.sub(r"<[^>]+>", "", str(item.get("by") or "User"))).strip()
    try:
        played_sec = max(int(float(item.get("played") or 0)), 0)
    except (TypeError, ValueError):
        played_sec = 0
    try:
        total_sec = max(int(float(item.get("seconds") or 0)), 0)
    except (TypeError, ValueError):
        total_sec = 0
    is_mystery = bool(item.get("mystery"))
    return {
        "title": "❓ Mystery Song Roulette" if is_mystery else str(item.get("title") or "Unknown"),
        "duration": str(item.get("dur") or "0:00"),
        "played": seconds_to_min(played_sec),
        "played_sec": played_sec,
        "total_sec": total_sec,
        "by": raw_by or "User",
        "vidid": "" if is_mystery else str(item.get("vidid") or ""),
        "streamtype": str(item.get("streamtype") or "audio"),
        "dedication": html.unescape(str(item.get("dedication") or "")),
        "mystery": is_mystery,
    }


async def _build_overview_payload_for(
    user: Optional[Dict[str, Any]], uid: int, is_sudo: bool
) -> Dict[str, Any]:
    now_mono = time.monotonic()
    if (now_mono - float(_COUNTS_CACHE.get("ts") or 0.0)) >= 20.0:
        try:
            su, sc, ct = await asyncio.gather(
                mongodb.tgusersdb.count_documents({"user_id": {"$gt": 0}}),
                mongodb.chats.count_documents({"chat_id": {"$lt": 0}}),
                track_cachedb.count_documents({}),
            )
            _COUNTS_CACHE.update({"ts": now_mono, "users": int(su), "chats": int(sc), "cached": int(ct)})
        except Exception:
            pass
    served_users = int(_COUNTS_CACHE.get("users") or 0)
    served_chats = int(_COUNTS_CACHE.get("chats") or 0)
    cached_tracks = int(_COUNTS_CACHE.get("cached") or 0)

    active_ids = list(await get_active_chats())
    sessions: List[Dict[str, Any]] = []
    arcade_prof = None

    async def _load_arcade() -> Optional[Dict[str, Any]]:
        if not user or uid <= 0:
            return None
        try:
            from AnnieXMedia.core.charts import get_arcade_profile

            return await get_arcade_profile(uid)
        except Exception:
            return None

    async def _build_session_item(cid: int, chk) -> Optional[Dict[str, Any]]:
        if isinstance(chk, Exception):
            return None
        is_member, can_ctrl, chat_title = chk
        if not is_member:
            return None
        q_items = db.get(cid) or []
        is_active = cid in active_ids and bool(q_items)
        fx_cfg = get_audio_settings(cid)
        q_total_sec = sum(max(0, int(t.get("seconds") or 0)) for t in q_items[1:] if isinstance(t, dict))
        from AnnieXMedia.core.reactions import get_reaction_counts

        async def _false() -> bool:
            return False

        async def _zero() -> int:
            return 0

        (
            vq_mode,
            fq_lim,
            req_mode,
            playing_now,
            loop_val,
            ap_on,
            al_on,
            at_on,
            adj_on,
            cm_on,
            cp_on,
            ws_on,
            alyr_on,
            m247_on,
        ) = await asyncio.gather(
            get_video_quality(cid),
            get_fairqueue_limit(cid),
            is_request_mode(cid),
            is_music_playing(cid) if is_active else _false(),
            get_loop(cid) if is_active else _zero(),
            is_autoplay(cid),
            is_autolevel(cid),
            is_autotrim(cid),
            is_autodj(cid),
            is_clean_mode(cid),
            is_clean_player(cid),
            is_welcome_song(cid),
            is_autolyrics(cid),
            is_247(cid),
        )
        return {
            "chat_id": cid,
            "title": chat_title,
            "active": is_active,
            "playing": playing_now,
            "loop": loop_val,
            "autoplay": ap_on,
            "fx": fx_cfg["fx"],
            "volume": fx_cfg["volume"],
            "speed": fx_cfg.get("speed", 1.0),
            "vquality": vq_mode,
            "fairqueue": fq_lim,
            "request_mode": req_mode,
            "autolevel": al_on,
            "autotrim": at_on,
            "autodj": adj_on,
            "clean_mode": cm_on,
            "clean_player": cp_on,
            "welcome_song": ws_on,
            "autolyrics": alyr_on,
            "is_247": m247_on,
            "sleep_sec": get_sleep_remaining(cid),
            "current": _serialize_track(q_items[0]) if q_items else None,
            "reactions": get_reaction_counts(cid, q_items[0]) if q_items else {},
            "queue": [_serialize_track(t) for t in q_items[1:25]] if len(q_items) > 1 else [],
            "queue_count": len(q_items),
            "queue_total_sec": q_total_sec,
            "can_control": can_ctrl,
        }

    if user:
        extra = [config.LOGGER_ID] if (is_sudo and config.LOGGER_ID < 0) else []
        candidate_ids = [int(c) for c in list(dict.fromkeys(active_ids + extra))[:25]]
        arcade_prof, checks = await asyncio.gather(
            _load_arcade(),
            asyncio.gather(*(_is_chat_admin(cid, uid) for cid in candidate_ids), return_exceptions=True),
        )
        built = await asyncio.gather(*(_build_session_item(cid, chk) for cid, chk in zip(candidate_ids, checks)))
        sessions = [s for s in built if s is not None]

    snap = get_health_snapshot()

    return {
        "authenticated": bool(user),
        "user": {
            "id": uid,
            "name": _display_name(user),
            "username": user.get("username") or "",
            "is_sudo": is_sudo,
            "arcade": arcade_prof,
        }
        if user
        else None,
        "bot": {
            "name": getattr(app, "name", None) or config.BOT_NAME,
            "username": getattr(app, "username", None) or config.BOT_USERNAME,
            "support_channel": config.SUPPORT_CHANNEL,
            "support_chat": config.SUPPORT_CHAT,
            "owner_username": config.OWNER_USERNAME,
        },
        "stats": {
            "uptime_sec": int(time.time() - _boot_),
            "active_calls": len(active_ids),
            "served_chats": served_chats,
            "served_users": served_users,
            "cached_tracks": cached_tracks,
            "cache_hits": cache_stats["tg_hits"] + cache_stats["disk_hits"],
            "self_heal": (
                snap
                if is_sudo
                else {
                    "bot_connected": bool(snap.get("bot_connected")),
                    "db_ok": bool(snap.get("db_ok")),
                    "recoveries": int(snap.get("recoveries", 0) or 0),
                }
            ),
        },
        "sessions": sessions,
    }


async def _handle_overview(headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    auth = _auth_user(headers)
    user = auth["user"] if auth else None
    uid = int(user["id"]) if user else 0
    if uid and await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    is_sudo = bool(uid and (uid == config.OWNER_ID or uid in SUDOERS))

    subject = uid or headers.get("x-client-ip") or "anon"
    if not _check_rate_limit(subject, "overview", 45, 60.0):
        return 429, {"error": "Polling too fast. Slow down."}

    return 200, await _build_overview_payload_for(user, uid, is_sudo)


async def build_sse_overview_snapshot(headers: Dict[str, str], query_str: str = "") -> Optional[Dict[str, Any]]:
    """Build live overview snapshot for authenticated EventSource clients (token via header or initData query)."""
    hdrs = dict(headers)
    if "x-telegram-init-data" not in hdrs and query_str:
        qs = parse_qs(query_str)
        if raw_id := (qs.get("init") or qs.get("initData") or [""])[0]:
            hdrs["x-telegram-init-data"] = raw_id
    auth = _auth_user(hdrs)
    if not auth:
        return None
    user = auth["user"]
    uid = int(user["id"])
    if await _is_user_banned(uid):
        return None
    is_sudo = bool(uid == config.OWNER_ID or uid in SUDOERS)
    return await _build_overview_payload_for(user, uid, is_sudo)


async def _handle_search(query_str: str, headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Open this Mini App inside Telegram to search and queue tracks."}
    if await _is_user_banned(int(auth["user"]["id"])):
        return 403, {"error": "Account banned."}
    uid = int(auth["user"]["id"])
    if not _check_rate_limit(uid, "search", 20, 60.0):
        return 429, {"error": "Too many search requests. Please wait a moment."}

    params = parse_qs(query_str)
    q = (params.get("q") or [""])[0].strip()
    if len(q) < 2 or len(q) > 120:
        return 400, {"error": "Provide a search query between 2 and 120 characters."}

    raw_items = None
    last_exc = None
    for attempt in range(2):
        try:
            res = await asyncio.wait_for(VideosSearch(q, limit=6).next(), timeout=10.0)
            raw_items = (res or {}).get("result") or [] if isinstance(res, dict) else []
            break
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(0.35)
    if raw_items is None:
        report_and_heal_error(last_exc or RuntimeError("Search failed"), source="webapp_search")
        return 502, {"error": f"Search error: {redact_secrets(str(last_exc))[:200]}"}

    tracks = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        vidid = str(item.get("id") or "")
        if not vidid:
            continue
        thumbs = item.get("thumbnails") or [{}]
        thumb = str(thumbs[-1].get("url") or "").split("?")[0] if thumbs else ""
        tracks.append(
            {
                "vidid": vidid,
                "title": str(item.get("title") or "Unknown"),
                "duration": str(item.get("duration") or "0:00"),
                "channel": str((item.get("channel") or {}).get("name") or "YouTube"),
                "views": str((item.get("viewCount") or {}).get("short") or ""),
                "thumb": thumb,
                "link": str(item.get("link") or f"https://www.youtube.com/watch?v={vidid}"),
            }
        )
    return 200, {"tracks": tracks}


async def _parse_target_chat(raw_target: Any) -> Optional[int]:
    if isinstance(raw_target, int) and not isinstance(raw_target, bool):
        return raw_target
    s = str(raw_target or "").strip()
    if not s:
        return None
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if _bot_ready():
        try:
            chat = await app.get_chat(s.lstrip("@"))
            return int(chat.id)
        except Exception:
            return None
    return None


async def _verify_play_access(
    headers: Dict[str, str], raw_target_chat: Any
) -> Tuple[Optional[Tuple[Dict[str, Any], int, int]], Optional[Tuple[int, Dict[str, Any]]]]:
    """Validate auth, ban/maintenance state, rate quota, target group, and play permissions."""
    auth = _auth_user(headers)
    if not auth:
        return None, (401, {"error": "Telegram authentication required."})
    user = auth["user"]
    uid = int(user["id"])

    if await _is_user_banned(uid):
        return None, (403, {"error": "You are banned from using this bot."})
    if not _check_rate_limit(uid, "play", 8, 60.0):
        return None, (429, {"error": "Too many play requests. Please slow down."})
    if await is_maintenance() is False and uid != config.OWNER_ID and uid not in SUDOERS:
        return None, (503, {"error": "Bot is currently in maintenance mode."})

    chat_id = await _parse_target_chat(raw_target_chat)
    if not chat_id or chat_id >= 0:
        return None, (400, {"error": "Valid group chat ID (-100...) is required."})

    is_member, can_ctrl, _ = await _is_chat_admin(chat_id, uid)
    if not is_member:
        return None, (403, {"error": "You must be a member of that group to queue music."})
    if await get_playtype(chat_id) != "Everyone" and not can_ctrl:
        return None, (403, {"error": "Only admins can play music in this group."})

    return (user, uid, chat_id), None


async def _send_now_playing_card(
    chat_id: int,
    vidid: str,
    raw_title: str,
    raw_dur: str,
    user_mention: str,
    _lang,
    dedication: str = "",
    *,
    vc_chat_id: Optional[int] = None,
) -> None:
    """Post the Now Playing stream photo card (falling back to text card if media fails)."""
    from AnnieXMedia.core.party_sync import register_and_clean_previous_card, schedule_mirror_event
    from AnnieXMedia.core.tasks import spawn_task

    vc_cid = vc_chat_id or chat_id
    bot_user = getattr(app, "username", None) or config.BOT_USERNAME
    cap = _lang["stream_1"].format(
        f"https://t.me/{bot_user}?start=info_{vidid}",
        html.escape(str(raw_title or "Unknown")[:23]),
        html.escape(str(raw_dur or "0:00")),
        user_mention,
    )
    if dedication:
        cap += f"\n\n💝 <b>ᴅᴇᴅɪᴄᴀᴛᴇᴅ :</b> {dedication}"
    markup = InlineKeyboardMarkup(stream_markup(_lang, vc_cid))
    run = None
    try:
        img = await get_thumb(vidid)
        run = await app.send_photo(chat_id, photo=img, caption=cap, parse_mode=ParseMode.HTML, reply_markup=markup)
    except Exception:
        try:
            run = await app.send_message(chat_id, text=cap, parse_mode=ParseMode.HTML, reply_markup=markup)
        except Exception:
            return
    if run and vc_cid in db and db[vc_cid]:
        db[vc_cid][0]["mystic"] = run
        db[vc_cid][0]["markup"] = "stream"
        spawn_task(register_and_clean_previous_card(chat_id, run), name=f"clean_np_{chat_id}")
        schedule_mirror_event(vc_cid, "play", db[vc_cid][0])
        try:
            from AnnieXMedia.plugins.tools.livecaption import start_auto_live_caption_if_enabled

            spawn_task(
                start_auto_live_caption_if_enabled(chat_id, vc_cid, db[vc_cid][0]),
                name=f"autolrc_{vc_cid}",
            )
        except Exception:
            pass


async def _handle_play(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    ctx, err_resp = await _verify_play_access(headers, body.get("chat_id"))
    if err_resp:
        return err_resp
    user, uid, chat_id = ctx

    query = str(body.get("query") or "").strip()
    is_video = bool(body.get("video", False))
    play_next = bool(body.get("play_next", False))
    is_secret = bool(body.get("secret", False))
    raw_ded = str(body.get("dedication") or "").strip()[:120]
    if is_secret:
        dedication_html = (
            f"🎭 Secret Admirer — “{html.escape(raw_ded)}”"
            if raw_ded
            else "🎭 Secret Confession"
        )
    else:
        dedication_html = html.escape(raw_ded) if raw_ded else ""
    hint_vidid = str(body.get("vidid") or "").strip()
    hint_title = str(body.get("title") or "").strip()

    if not query or len(query) > 200:
        return 400, {"error": "Provide a song name or YouTube URL."}

    if "://" in query:
        if not await YouTube.exists(query) or not await is_safe_http_url(query):
            return 400, {"error": "Only public YouTube URLs or song names are supported."}

    use_vid = bool(_YOUTUBE_ID_RE.match(hint_vidid))
    resolve_target = hint_vidid if use_vid else query
    try:
        details, vidid = await YouTube.track(resolve_target, videoid=True if use_vid else None)
    except Exception:
        return 404, {"error": "Could not resolve track details."}

    title = str(details.get("title") or hint_title or "Unknown").title()
    duration_min = details.get("duration_min")
    if not duration_min:
        return 400, {"error": "Live streams are not supported from the Mini App."}
    dur_sec = time_to_seconds(duration_min)
    if dur_sec <= 0 or dur_sec > config.DURATION_LIMIT:
        return 400, {"error": f"Track exceeds duration limit ({config.DURATION_LIMIT_MIN} min)."}

    safe_dur = html.escape(str(duration_min))
    _, can_ctrl, _ = await _is_chat_admin(chat_id, uid)

    if not can_ctrl:
        from AnnieXMedia.core.party_sync import is_track_blocked_for_chat

        blocked_kw = await is_track_blocked_for_chat(chat_id, title, dur_sec)
        if blocked_kw:
            return 400, {"error": f"Track blocked by group clean filter ({blocked_kw})."}

    if not can_ctrl:
        from AnnieXMedia.plugins.admins.djmode import maybe_submit_dj_request

        req_id = await maybe_submit_dj_request(
            vc_chat_id=chat_id,
            original_chat_id=chat_id,
            user_id=uid,
            user_name="🎭 Secret Admirer" if is_secret else _display_name(user),
            details=details,
            streamtype="youtube",
            video=is_video,
            extra={"dedication": dedication_html} if dedication_html else None,
        )
        if req_id:
            return 200, {"ok": True, "status": "requested", "title": title}

    async with _play_lock_for(chat_id):
        try:
            await check_queue_constraints(chat_id, uid, bypass_fairqueue=can_ctrl)
        except Exception as exc:
            return 400, {"error": str(exc)[:220]}

        was_active = await is_active_chat(chat_id)
        if not was_active:
            ok_ass, err_ass = await ensure_assistant_in_chat(chat_id)
            if not ok_ass:
                return 400, {"error": err_ass or "Assistant could not join that group."}

        try:
            file_path, direct = await YouTube.download(
                vidid, None, video=is_video, videoid=vidid, title=title
            )
        except Exception as exc:
            report_and_heal_error(exc, source="webapp_download", chat_id=chat_id)
            return 502, {"error": f"Download error: {redact_secrets(str(exc))[:200]}"}

        if not file_path:
            return 502, {"error": "Failed to fetch track audio/video."}

        user_name = html.escape(_display_name(user))
        user_mention = "🎭 Secret Admirer" if is_secret else f"<a href='tg://user?id={uid}'>{user_name}</a>"
        language = await get_lang(chat_id)
        _ = get_string(language)
        stream_label = "video" if is_video else "audio"
        thumb_url = str(details.get("thumb") or "")
        extra_meta = {"dedication": dedication_html} if dedication_html else None

        try:
            stored_ref = file_path if (direct is not False or str(file_path).startswith(("http://", "https://"))) else f"vid_{vidid}"
            if await is_active_chat(chat_id):
                async with StreamController._lock_for(chat_id):
                    await put_queue(
                        chat_id,
                        chat_id,
                        stored_ref,
                        title,
                        duration_min,
                        user_mention,
                        vidid,
                        uid,
                        stream_label,
                        extra=extra_meta,
                    )
                    q_now = db.get(chat_id) or []
                    if play_next and can_ctrl and len(q_now) > 2:
                        item = q_now.pop(-1)
                        q_now.insert(1, item)
                        pos = 1
                        schedule_snapshot_save(chat_id, force=True)
                        schedule_prefetch_next(chat_id)
                    else:
                        pos = max(len(q_now) - 1, 1)
                try:
                    await app.send_message(
                        chat_id=chat_id,
                        text=_["queue_4"].format(pos, html.escape(title[:27]), safe_dur, user_mention),
                        parse_mode=ParseMode.HTML,
                        reply_markup=InlineKeyboardMarkup(aq_markup(_, chat_id)),
                    )
                except Exception:
                    pass
                return 200, {"ok": True, "status": "queued", "position": pos, "title": title}

            async with StreamController._lock_for(chat_id):
                db[chat_id] = []
            await StreamController.join_call(
                chat_id, chat_id, file_path, video=is_video, image=thumb_url
            )
            try:
                async with StreamController._lock_for(chat_id):
                    await put_queue(
                        chat_id,
                        chat_id,
                        stored_ref,
                        title,
                        duration_min,
                        user_mention,
                        vidid,
                        uid,
                        stream_label,
                        extra=extra_meta,
                    )
                    if db.get(chat_id) and isinstance(db[chat_id][0], dict):
                        db[chat_id][0]["played_started_at"] = time.time()
            except Exception:
                await StreamController.stop_stream(chat_id)
                raise
            await _send_now_playing_card(
                chat_id, vidid, title, str(duration_min), user_mention, _, dedication=dedication_html
            )
            return 200, {"ok": True, "status": "playing", "title": title}
        except Exception as exc:
            if type(exc).__name__ != "AssistantErr":
                report_and_heal_error(exc, source="webapp_play", chat_id=chat_id)
            return 400, {"error": redact_secrets(str(exc))[:240]}


async def _handle_control(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Telegram authentication required."}
    uid = int(auth["user"]["id"])
    if uid in BANNED_USERS or await is_banned_user(uid) or await is_gbanned_user(uid):
        return 403, {"error": "You are banned from using this bot."}
    if not _check_rate_limit(uid, "control", 30, 60.0):
        return 429, {"error": "Too many control requests. Please slow down."}
    if await is_maintenance() is False and uid != config.OWNER_ID and uid not in SUDOERS:
        return 503, {"error": "Bot is currently in maintenance mode."}

    chat_id = await _parse_target_chat(body.get("chat_id"))
    action = str(body.get("action") or "").strip().lower()

    if not chat_id or chat_id >= 0:
        return 400, {"error": "Valid group chat ID (-100...) is required."}
    is_member, can_ctrl, _ = await _is_chat_admin(chat_id, uid)
    if not is_member or not can_ctrl:
        return 403, {"error": "Admin rights required for this voice chat."}

    if action == "autoplay":
        cur = await is_autoplay(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        if target:
            await autoplay_on(chat_id)
        else:
            await autoplay_off(chat_id)
        return 200, {"ok": True, "action": "autoplay", "enabled": target}

    if action == "247":
        cur = await is_247(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        if target:
            await enable_247(chat_id)
        else:
            await disable_247(chat_id)
        return 200, {"ok": True, "action": "247", "enabled": target}

    if action == "vquality":
        mode = str(body.get("value") or "auto").strip().lower()
        if mode not in ("auto", "480p", "720p"):
            return 400, {"error": "Unsupported video quality preset."}
        saved = await StreamController.apply_video_quality(chat_id, mode)
        return 200, {"ok": True, "action": "vquality", "vquality": saved}

    if action == "autolevel":
        cur = await is_autolevel(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        cfg = await StreamController.apply_audio_settings(chat_id, autolevel=target)
        return 200, {"ok": True, "action": "autolevel", "enabled": bool(cfg.get("autolevel"))}

    if action == "autotrim":
        cur = await is_autotrim(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        cfg = await StreamController.apply_audio_settings(chat_id, trim=target)
        return 200, {"ok": True, "action": "autotrim", "enabled": bool(cfg.get("trim"))}

    if action == "autolyrics":
        cur = await is_autolyrics(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        saved = await set_autolyrics(chat_id, target)
        try:
            from AnnieXMedia.plugins.tools.livecaption import start_auto_live_caption_if_enabled, stop_live_caption

            if not saved:
                stop_live_caption(chat_id)
            else:
                cur_q = db.get(chat_id)
                if cur_q and isinstance(cur_q[0], dict) and await is_active_chat(chat_id):
                    await start_auto_live_caption_if_enabled(chat_id, chat_id, cur_q[0])
        except Exception:
            pass
        return 200, {"ok": True, "action": "autolyrics", "enabled": saved}

    if action == "autodj":
        cur = await is_autodj(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        saved = await set_autodj(chat_id, target)
        return 200, {"ok": True, "action": "autodj", "enabled": saved}

    if action == "clean_player":
        cur = await is_clean_player(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        saved = await set_clean_player(chat_id, target)
        return 200, {"ok": True, "action": "clean_player", "enabled": saved}

    if action == "clean_mode":
        cur = await is_clean_mode(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        saved = await set_clean_mode(chat_id, target)
        return 200, {"ok": True, "action": "clean_mode", "enabled": saved}

    if action == "welcome_song":
        cur = await is_welcome_song(chat_id)
        target = _parse_toggle_target(body.get("value"), cur)
        saved = await set_welcome_song(chat_id, target)
        return 200, {"ok": True, "action": "welcome_song", "enabled": saved}

    if action == "auto_all":
        target = _parse_toggle_target(body.get("value"), False)
        res = await set_all_chat_auto(chat_id, target)
        if await is_active_chat(chat_id):
            await StreamController.apply_audio_settings(chat_id, autolevel=target, trim=target)
        return 200, {"ok": True, "action": "auto_all", "states": res}

    if not await is_active_chat(chat_id):
        return 404, {"error": "No active voice chat stream in that group."}

    try:
        if action == "fx":
            mode = str(body.get("value") or "normal").strip().lower()
            if mode not in AUDIO_FX_FILTERS:
                return 400, {"error": "Unsupported audio filter preset."}
            cfg = await StreamController.apply_audio_settings(chat_id, fx=mode)
            return 200, {"ok": True, "action": "fx", "fx": cfg["fx"], "volume": cfg["volume"]}

        if action == "volume":
            try:
                vol = int(body.get("value", 100))
            except (TypeError, ValueError):
                return 400, {"error": "Invalid volume level."}
            vol = max(10, min(200, vol))
            cfg = await StreamController.apply_audio_settings(chat_id, volume=vol)
            return 200, {"ok": True, "action": "volume", "fx": cfg["fx"], "volume": cfg["volume"], "speed": cfg.get("speed", 1.0)}

        if action == "speed":
            try:
                spd = float(body.get("value", 1.0))
            except (TypeError, ValueError):
                return 400, {"error": "Invalid speed multiplier."}
            if not (0.5 <= spd <= 2.0):
                return 400, {"error": "Speed must be between 0.5x and 2.0x."}
            cfg = await StreamController.apply_audio_settings(chat_id, speed=spd)
            return 200, {"ok": True, "action": "speed", "fx": cfg["fx"], "volume": cfg["volume"], "speed": cfg.get("speed", 1.0)}

        if action == "sleep":
            try:
                mins = int(body.get("value", 0))
            except (TypeError, ValueError):
                return 400, {"error": "Invalid sleep timer duration."}
            mins = max(0, min(360, mins))
            remaining = set_sleep_timer(chat_id, mins)
            return 200, {"ok": True, "action": "sleep", "minutes": mins, "sleep_sec": remaining}

        if action == "pause":
            if await is_music_playing(chat_id):
                await StreamController.pause_stream(chat_id)
                await music_off(chat_id)
            return 200, {"ok": True, "action": "paused"}

        if action == "resume":
            if not await is_music_playing(chat_id):
                await StreamController.resume_stream(chat_id)
                await music_on(chat_id)
            return 200, {"ok": True, "action": "resumed"}

        if action == "skip":
            if not (db.get(chat_id) or []):
                return 404, {"error": "Queue is empty."}
            assistant = await group_assistant(StreamController, chat_id)
            if assistant is None:
                return 503, {"error": "Assistant is currently disconnected."}
            await set_loop(chat_id, 0)
            await StreamController.play(assistant, chat_id)
            if await is_active_chat(chat_id):
                await music_on(chat_id)
            return 200, {"ok": True, "action": "skipped"}

        if action == "stop":
            await StreamController.stop_stream(chat_id)
            await set_loop(chat_id, 0)
            return 200, {"ok": True, "action": "stopped"}

        if action == "loop":
            try:
                val = max(0, min(10, int(body.get("value", 0))))
            except (TypeError, ValueError):
                return 400, {"error": "Invalid loop value."}
            await set_loop(chat_id, val)
            return 200, {"ok": True, "action": "loop", "value": val}

        if action == "seek":
            async with StreamController._lock_for(chat_id):
                playing = db.get(chat_id) or []
                if not playing or not isinstance(playing[0], dict):
                    return 404, {"error": "No active track to seek."}
                head = playing[0]
                try:
                    dur_sec = int(head.get("seconds") or 0)
                except (TypeError, ValueError):
                    dur_sec = 0
                if dur_sec <= 12:
                    return 400, {"error": "Track duration is too short or live to seek."}
                try:
                    target_sec = max(1, min(dur_sec - 5, int(body.get("value", 0))))
                except (TypeError, ValueError):
                    return 400, {"error": "Invalid seek timestamp."}
                file_path = str(head.get("file") or "")
                head_vid = str(head.get("vidid") or "")
                head_dur = str(head.get("dur") or seconds_to_min(dur_sec))
                head_mode = str(head.get("streamtype") or "audio")
                speed_path = head.get("speed_path")
                head_copy = dict(head)
            if speed_path:
                file_path = str(speed_path)
            elif "vid_" in file_path:
                resolved, direct, _ = await resolve_track_source(
                    head_copy, is_video=(head_mode == "video"), prefer_download=True
                )
                if not resolved:
                    return 400, {"error": "Could not resolve seekable stream."}
                file_path = resolved
                if direct is not False:
                    async with StreamController._lock_for(chat_id):
                        q_chk = db.get(chat_id) or []
                        if q_chk and isinstance(q_chk[0], dict) and str(q_chk[0].get("vidid") or "") == head_vid:
                            old_f = q_chk[0].get("file")
                            if old_f and old_f != resolved and old_f in config.autoclean:
                                with contextlib.suppress(ValueError):
                                    config.autoclean.remove(old_f)
                            q_chk[0]["file"] = resolved
                            if not str(resolved).startswith(("http://", "https://")) and resolved not in config.autoclean:
                                config.autoclean.append(resolved)
            elif "index_" in file_path:
                file_path = head_vid
            await StreamController.seek_stream(
                chat_id,
                file_path,
                seconds_to_min(target_sec),
                head_dur,
                head_mode,
            )
            async with StreamController._lock_for(chat_id):
                playing = db.get(chat_id) or []
                if playing and isinstance(playing[0], dict) and str(playing[0].get("vidid") or "") == head_vid:
                    playing[0]["played"] = target_sec
                    playing[0]["_played_f"] = float(target_sec)
                    playing[0]["_seeker_last_int"] = int(target_sec)
                    playing[0]["played_started_at"] = time.time()
            await music_on(chat_id)
            return 200, {"ok": True, "action": "seek", "played_sec": target_sec}

        if action == "shuffle":
            async with StreamController._lock_for(chat_id):
                q_list = db.get(chat_id) or []
                if len(q_list) > 2:
                    head = q_list.pop(0)
                    random.shuffle(q_list)
                    q_list.insert(0, head)
                    schedule_snapshot_save(chat_id, force=True)
                    schedule_prefetch_next(chat_id)
            return 200, {"ok": True, "action": "shuffled"}

        if action == "clear_queue":
            removed_items = []
            async with StreamController._lock_for(chat_id):
                q_list = db.get(chat_id) or []
                if len(q_list) > 1:
                    removed_items = q_list[1:]
                    db[chat_id] = [q_list[0]]
                    schedule_snapshot_save(chat_id, force=True)
            for item in removed_items:
                await auto_clean(item)
            return 200, {"ok": True, "action": "cleared"}

        if action in ("remove", "move_top", "move_up", "move_down"):
            async with StreamController._lock_for(chat_id):
                q_list = db.get(chat_id) or []
                try:
                    q_idx = int(body.get("value", -1))
                except (TypeError, ValueError):
                    return 400, {"error": "Invalid queue position."}
                if q_idx < 1 or q_idx >= len(q_list):
                    return 404, {"error": "Queued track not found."}
                if action == "remove":
                    removed = q_list.pop(q_idx)
                    await auto_clean(removed)
                    schedule_snapshot_save(chat_id, force=True)
                    schedule_prefetch_next(chat_id)
                    return 200, {"ok": True, "action": "removed"}
                if action == "move_up":
                    if q_idx > 1:
                        q_list[q_idx - 1], q_list[q_idx] = q_list[q_idx], q_list[q_idx - 1]
                        schedule_snapshot_save(chat_id, force=True)
                        schedule_prefetch_next(chat_id)
                    return 200, {"ok": True, "action": "moved_up"}
                if action == "move_down":
                    if q_idx < len(q_list) - 1:
                        q_list[q_idx], q_list[q_idx + 1] = q_list[q_idx + 1], q_list[q_idx]
                        schedule_snapshot_save(chat_id, force=True)
                        schedule_prefetch_next(chat_id)
                    return 200, {"ok": True, "action": "moved_down"}
                if q_idx > 1:
                    moved = q_list.pop(q_idx)
                    q_list.insert(1, moved)
                    schedule_snapshot_save(chat_id, force=True)
                    schedule_prefetch_next(chat_id)
                return 200, {"ok": True, "action": "moved_top"}

        return 400, {"error": "Unsupported action."}
    except Exception as exc:
        if type(exc).__name__ != "AssistantErr":
            report_and_heal_error(exc, source=f"webapp_ctrl:{action}", chat_id=chat_id)
        return 500, {"error": redact_secrets(str(exc))[:240]}


async def _handle_game_score(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    game = str(body.get("game") or "").strip().lower()
    if game not in GAME_LABELS:
        return 400, {"error": "Unknown game."}
    try:
        score = int(body.get("score"))
    except (TypeError, ValueError):
        return 400, {"error": "Score must be an integer."}
    if score < 0 or score > 1_000_000:
        return 400, {"error": "Score out of valid bounds."}

    auth = _auth_user(headers)
    launch_payload = None
    if launch_tok := str(body.get("launch") or "").strip():
        launch_payload = verify_game_launch(launch_tok)

    if auth:
        user = auth["user"]
        uid = int(user["id"])
        name = _display_name(user)
        uname = str(user.get("username") or "")
    elif launch_payload:
        uid = int(launch_payload["user_id"])
        name = str(launch_payload.get("name") or f"Player {uid}")[:48]
        uname = str(launch_payload.get("username") or "")
    else:
        return 401, {"error": "Open inside Telegram to save leaderboard scores."}

    if await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "score", 20, 60.0):
        return 429, {"error": "Too many score submissions. Please wait a moment."}

    now = int(time.time())
    old_doc = await game_scoresdb.find_one({"user_id": uid, "game": game})
    prev_best = int((old_doc or {}).get("score") or 0)
    await game_scoresdb.update_one(
        {"user_id": uid, "game": game},
        {
            "$max": {"score": score},
            "$set": {"name": name, "username": uname, "updated_at": now},
        },
        upsert=True,
    )

    # Also update native BotFather High Score card if opened from callback_game
    if launch_payload and _bot_ready():
        try:
            inline_id = launch_payload.get("inline_message_id")
            chat_id = launch_payload.get("chat_id")
            msg_id = launch_payload.get("message_id")
            if inline_id:
                await app.set_game_score(user_id=uid, score=score, inline_message_id=inline_id)
            elif chat_id and msg_id:
                await app.set_game_score(
                    user_id=uid, score=score, chat_id=int(chat_id), message_id=int(msg_id)
                )
        except Exception:
            pass

    profile = None
    if score > 0:
        try:
            from AnnieXMedia.core.charts import update_arcade_profile

            profile = await update_arcade_profile(
                uid, name, game, score, is_new_best=(score > prev_best)
            )
        except Exception:
            profile = None

    lb = await get_leaderboard_data(game, limit=15, user_id=uid)
    return 200, {"ok": True, **lb, "profile": profile}


async def _handle_lyrics(query_str: str, headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    auth = _auth_user(headers)
    rl_subj = int(auth["user"]["id"]) if auth else (headers.get("x-client-ip") or "guest")
    if not _check_rate_limit(rl_subj, "lyrics", 30, 60.0):
        return 429, {"error": "Too many lyrics requests. Wait a moment."}

    params = parse_qs(query_str)
    raw_title = (params.get("title") or [""])[0].strip()
    if len(raw_title) < 2 or len(raw_title) > 150:
        return 400, {"error": "Provide a valid track title."}
    try:
        target_sec = max(0, min(3600, int((params.get("dur") or ["0"])[0])))
    except (TypeError, ValueError):
        target_sec = 0

    return 200, await fetch_lyrics_data(raw_title, target_sec=target_sec)


async def _handle_playlists_get(headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Open inside Telegram to access your Saved Tracks."}
    uid = int(auth["user"]["id"])
    if await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "pl_read", 30, 60.0):
        return 429, {"error": "Too many playlist requests. Slow down."}
    doc = await playlistsdb.find_one({"user_id": uid})
    tracks = list((doc or {}).get("tracks") or [])[:50]
    return 200, {"ok": True, "tracks": tracks}


async def _handle_playlist_save(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Telegram authentication required."}
    uid = int(auth["user"]["id"])
    if await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "pl_write", 30, 60.0):
        return 429, {"error": "Too many playlist edits. Slow down."}

    vidid = str(body.get("vidid") or "").strip()
    title = str(body.get("title") or "").strip()[:120]
    raw_dur = str(body.get("duration") or "3:30").strip()[:16]
    duration = raw_dur if _DURATION_RE.match(raw_dur) else "3:30"
    thumb = str(body.get("thumb") or "").strip()[:260]
    if not _YOUTUBE_ID_RE.match(vidid) or not title:
        return 400, {"error": "Valid YouTube track vidid and title are required."}

    if not thumb or not await is_safe_http_url(thumb):
        thumb = f"https://img.youtube.com/vi/{vidid}/hqdefault.jpg"

    async with _pl_lock_for(uid):
        doc = await playlistsdb.find_one({"user_id": uid})
        tracks = [t for t in ((doc or {}).get("tracks") or []) if isinstance(t, dict) and t.get("vidid") != vidid]
        tracks.insert(
            0,
            {
                "vidid": vidid,
                "title": title,
                "duration": duration,
                "thumb": thumb,
                "link": f"https://www.youtube.com/watch?v={vidid}",
            },
        )
        tracks = tracks[:50]
        await playlistsdb.update_one(
            {"user_id": uid},
            {"$set": {"tracks": tracks, "updated_at": int(time.time())}},
            upsert=True,
        )
    return 200, {"ok": True, "tracks": tracks}


async def _handle_playlist_delete(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Telegram authentication required."}
    uid = int(auth["user"]["id"])
    if await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "pl_write", 30, 60.0):
        return 429, {"error": "Too many playlist edits. Slow down."}
    vidid = str(body.get("vidid") or "").strip()
    if not _YOUTUBE_ID_RE.match(vidid):
        return 400, {"error": "Valid track vidid is required."}

    async with _pl_lock_for(uid):
        doc = await playlistsdb.find_one({"user_id": uid})
        tracks = [t for t in ((doc or {}).get("tracks") or []) if isinstance(t, dict) and t.get("vidid") != vidid]
        await playlistsdb.update_one(
            {"user_id": uid},
            {"$set": {"tracks": tracks, "updated_at": int(time.time())}},
            upsert=True,
        )
    return 200, {"ok": True, "tracks": tracks}


async def enqueue_track_batch(
    chat_id: int,
    uid: int,
    user_mention: str,
    tracks: List[Dict[str, Any]],
    *,
    max_count: int = 10,
    original_chat_id: Optional[int] = None,
    bypass_fairqueue: bool = False,
) -> Tuple[int, Optional[str]]:
    """Shared VC batch-queuing helper for Mini App, /toptracks, and /playplaylist."""
    orig_cid = original_chat_id or chat_id
    _ = get_string(await get_lang(orig_cid))
    queued_count = 0

    async with _play_lock_for(chat_id):
        if not await is_active_chat(chat_id):
            ok_ass, err_ass = await ensure_assistant_in_chat(chat_id)
            if not ok_ass:
                return 0, err_ass or "Assistant could not join that group."

        for item in tracks[:max_count]:
            if len(db.get(chat_id) or []) >= config.MAX_QUEUE_SIZE:
                break
            try:
                await check_queue_constraints(chat_id, uid, bypass_fairqueue=(bypass_fairqueue or uid in SUDOERS))
            except Exception as q_exc:
                if queued_count == 0:
                    return 0, str(q_exc)[:220]
                break
            if not isinstance(item, dict):
                continue
            vid = str(item.get("vidid") or "").strip()
            t_title = str(item.get("title") or vid or "Track").strip()[:120].title()
            t_dur = str(item.get("duration") or "3:30")
            if not _YOUTUBE_ID_RE.match(vid):
                # Resolve title via YouTube lookup if chart came from hashed ID
                try:
                    details, resolved_vid = await YouTube.track(t_title)
                    if resolved_vid and _YOUTUBE_ID_RE.match(resolved_vid):
                        vid = resolved_vid
                        t_dur = str((details or {}).get("duration_min") or t_dur)
                    else:
                        continue
                except Exception:
                    continue
            t_dur_sec = time_to_seconds(t_dur)
            if t_dur_sec and t_dur_sec > config.DURATION_LIMIT:
                continue
            from AnnieXMedia.core.party_sync import is_track_blocked_for_chat

            if uid not in SUDOERS and await is_track_blocked_for_chat(orig_cid, t_title, t_dur_sec or 0):
                continue
            if await is_active_chat(chat_id):
                async with StreamController._lock_for(chat_id):
                    await put_queue(chat_id, orig_cid, f"vid_{vid}", t_title, t_dur, user_mention, vid, uid, "audio")
                queued_count += 1
            else:
                try:
                    file_path, direct = await YouTube.download(vid, None, video=False, videoid=vid, title=t_title)
                except Exception:
                    continue
                if not file_path:
                    continue
                async with StreamController._lock_for(chat_id):
                    db[chat_id] = []
                try:
                    await StreamController.join_call(chat_id, orig_cid, file_path, video=False)
                except Exception as exc:
                    if type(exc).__name__ != "AssistantErr":
                        report_and_heal_error(exc, source="batch_join", chat_id=chat_id)
                    return queued_count, redact_secrets(str(exc))[:240]
                stored_ref = file_path if (direct is not False or str(file_path).startswith(("http://", "https://"))) else f"vid_{vid}"
                try:
                    async with StreamController._lock_for(chat_id):
                        await put_queue(
                            chat_id,
                            orig_cid,
                            stored_ref,
                            t_title,
                            t_dur,
                            user_mention,
                            vid,
                            uid,
                            "audio",
                        )
                        if db.get(chat_id) and isinstance(db[chat_id][0], dict):
                            db[chat_id][0]["played_started_at"] = time.time()
                except Exception:
                    await StreamController.stop_stream(chat_id)
                    raise
                await _send_now_playing_card(orig_cid, vid, t_title, t_dur, user_mention, _, vc_chat_id=chat_id)
                queued_count += 1

    if queued_count == 0:
        return 0, "Could not start playlist tracks."
    return queued_count, None


async def _handle_playlist_play(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    ctx, err_resp = await _verify_play_access(headers, body.get("chat_id"))
    if err_resp:
        return err_resp
    user, uid, chat_id = ctx

    doc = await playlistsdb.find_one({"user_id": uid})
    saved_tracks = list((doc or {}).get("tracks") or [])[:10]
    if not saved_tracks:
        return 404, {"error": "Your Saved Library is empty."}

    user_name = html.escape(_display_name(user))
    user_mention = f"<a href='tg://user?id={uid}'>{user_name}</a>"
    queued_count, err_msg = await enqueue_track_batch(chat_id, uid, user_mention, saved_tracks, max_count=10)
    if queued_count == 0:
        code = 400 if err_msg and "Assistant" in err_msg else 502
        return code, {"error": err_msg or "Could not start saved playlist tracks."}
    return 200, {"ok": True, "queued_count": queued_count}


def _collect_system_metrics() -> Dict[str, Any]:
    """Read container-aware RAM/RSS, CPU, disk, and app quota metrics inside a worker thread."""
    cm = _read_container_metrics()
    info: Dict[str, Any] = {
        "python": platform.python_version(),
        "psutil_available": False,
        "cpu_pct": 0.0,
        "ram_used_mb": round(float(cm["used_mb"]), 1),
        "ram_free_mb": round(float(cm["free_mb"]), 1),
        "ram_total_mb": round(float(cm["total_mb"]), 1),
        "ram_pct": round(float(cm["ram_pct"]), 1),
        "rss_mb": round(float(cm["rss_mb"]), 1),
        "disk_used_gb": round(float(cm["disk_used_mb"]) / 1024.0, 2),
        "disk_free_gb": round(float(cm["disk_free_mb"]) / 1024.0, 2),
        "disk_total_gb": round(float(cm["disk_total_mb"]) / 1024.0, 2),
        "disk_pct": round(float(cm["disk_pct"]), 1),
        "app_used_mb": round(float(cm.get("app_used_mb", 0.0)), 2),
        "app_free_mb": round(float(cm.get("app_free_mb", 0.0)), 2),
        "app_quota_mb": round(float(cm.get("app_quota_mb", 2000.0)), 1),
        "app_pct": round(float(cm.get("app_pct", 0.0)), 1),
    }
    try:
        import psutil

        info.update(
            {
                "psutil_available": True,
                "cpu_pct": round(float(psutil.cpu_percent(interval=0.1)), 1),
            }
        )
    except Exception:
        pass
    return info


def _require_sudo(headers: Dict[str, str]) -> Tuple[Optional[int], Optional[Tuple[int, Dict[str, Any]]]]:
    auth = _auth_user(headers)
    if not auth:
        return None, (401, {"error": "Telegram authentication required."})
    uid = int(auth["user"]["id"])
    if uid != config.OWNER_ID and uid not in SUDOERS:
        return None, (403, {"error": "Owner or Sudo privileges required."})
    return uid, None


async def _build_telemetry_payload() -> Dict[str, Any]:
    sys_metrics = await asyncio.to_thread(_collect_system_metrics)
    active_ids = list(await get_active_chats())
    try:
        db_tracks = await track_cachedb.count_documents({})
    except Exception:
        db_tracks = 0
    hits = int(cache_stats.get("tg_hits", 0)) + int(cache_stats.get("disk_hits", 0))
    misses = int(cache_stats.get("misses", 0))
    total_req = hits + misses
    hit_rate = round((hits / total_req) * 100, 1) if total_req > 0 else 100.0
    return {
        "uptime_sec": int(time.time() - _boot_),
        "active_calls": len(active_ids),
        "active_tasks": active_task_count(),
        "mode_247_groups": await get_247_count(),
        "system": sys_metrics,
        "self_heal": get_health_snapshot(),
        "cache": {
            "disk_hits": int(cache_stats.get("disk_hits", 0)),
            "tg_hits": int(cache_stats.get("tg_hits", 0)),
            "uploads": int(cache_stats.get("uploads", 0)),
            "misses": misses,
            "hit_rate_pct": hit_rate,
            "db_tracks": db_tracks,
        },
        "waterfall": {
            "rescues": int(waterfall_stats.get("rescues", 0)),
            "yt_bot_blocks": int(waterfall_stats.get("yt_bot_blocks", 0)),
            "yt_bot_cooldown_sec": get_yt_bot_cooldown_sec(),
            "sources": dict(waterfall_stats.get("sources") or {}),
        },
    }


async def _handle_telemetry(headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    uid, err = _require_sudo(headers)
    if err:
        return err
    if not _check_rate_limit(uid, "telemetry", 30, 60.0):
        return 429, {"error": "Too many telemetry requests."}
    return 200, await _build_telemetry_payload()


async def _handle_telemetry_action(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    uid, err = _require_sudo(headers)
    if err:
        return err
    if not _check_rate_limit(uid, "tel_act", 12, 60.0):
        return 429, {"error": "Please wait before repeating maintenance actions."}
    act = str(body.get("action") or "").strip().lower()
    if act == "heal_now":
        await run_heal_cycle()
    elif act == "prune_cache":
        from AnnieXMedia.core.dir import snapshot_protected_paths

        prot = snapshot_protected_paths()
        await asyncio.to_thread(prune_storage_cache, protected_paths=prot)
    elif act == "backup_clean":
        from AnnieXMedia.core.self_heal import backup_and_clean_storage

        res = await backup_and_clean_storage(reason="webapp_telemetry", trigger_user_id=uid)
        return 200, {"ok": True, "action": act, "backup_clean": res, "telemetry": await _build_telemetry_payload()}
    elif act == "clear_yt_cache":
        await clear_youtube_caches()
    else:
        return 400, {"error": "Unsupported telemetry action."}
    return 200, {"ok": True, "action": act, "telemetry": await _build_telemetry_payload()}


async def _handle_radio(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """Start one of the curated Vibe Radio stations directly from the Mini App."""
    from AnnieXMedia.plugins.play.radio import _STATIONS

    ctx, err_resp = await _verify_play_access(headers, body.get("chat_id"))
    if err_resp:
        return err_resp
    user, uid, chat_id = ctx
    station_key = str(body.get("station") or "lofi").strip().lower()
    st = _STATIONS.get(station_key)
    if not st:
        return 400, {"error": "Unknown radio station."}

    query = random.choice(st["queries"])
    try:
        res = await asyncio.wait_for(VideosSearch(query, limit=8).next(), timeout=10.0)
        items = [
            {
                "vidid": str(it.get("id") or ""),
                "title": str(it.get("title") or "Track"),
                "duration": str(it.get("duration") or "3:30"),
            }
            for it in ((res or {}).get("result") or [])
            if isinstance(it, dict) and it.get("id") and it.get("duration")
        ]
    except Exception:
        items = []
    if not items:
        return 502, {"error": "Could not fetch tracks for that radio station."}

    random.shuffle(items)
    await autoplay_on(chat_id)
    user_mention = f"<a href='tg://user?id={uid}'>{html.escape(_display_name(user))}</a>"
    queued_count, err_msg = await enqueue_track_batch(chat_id, uid, user_mention, items[:3], max_count=3)
    if queued_count == 0:
        return 400, {"error": err_msg or "Could not tune Vibe Radio."}
    return 200, {"ok": True, "station": station_key, "queued": queued_count}


async def _handle_gplaylist_get(query_str: str, headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    from AnnieXMedia.core.party_sync import get_group_playlist

    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Telegram authentication required."}
    uid = int(auth["user"]["id"])
    if await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "gpl_read", 30, 60.0):
        return 429, {"error": "Too many playlist requests."}
    params = parse_qs(query_str)
    chat_id = await _parse_target_chat((params.get("chat_id") or [""])[0])
    if not chat_id or chat_id >= 0:
        return 400, {"error": "Valid group chat_id required."}
    is_mem, _, _ = await _is_chat_admin(chat_id, uid)
    if not is_mem:
        return 403, {"error": "You must be a member of that group."}
    return 200, {"ok": True, "chat_id": chat_id, "tracks": await get_group_playlist(chat_id)}


async def _handle_gplaylist_add(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    from AnnieXMedia.core.party_sync import add_to_group_playlist, get_group_playlist

    ctx, err_resp = await _verify_play_access(headers, body.get("chat_id"))
    if err_resp:
        return err_resp
    user, _uid, chat_id = ctx
    ok, msg = await add_to_group_playlist(
        chat_id,
        {"vidid": body.get("vidid"), "title": body.get("title"), "duration": body.get("duration") or "3:30"},
        _display_name(user),
    )
    return (200 if ok else 400), {"ok": ok, "message": msg, "tracks": await get_group_playlist(chat_id)}


async def _handle_gplaylist_play(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    from AnnieXMedia.core.party_sync import get_group_playlist

    ctx, err_resp = await _verify_play_access(headers, body.get("chat_id"))
    if err_resp:
        return err_resp
    user, uid, chat_id = ctx
    tracks = await get_group_playlist(chat_id)
    if not tracks:
        return 400, {"error": "Group shared playlist is empty."}
    user_mention = f"<a href='tg://user?id={uid}'>{html.escape(_display_name(user))}</a>"
    cnt, err = await enqueue_track_batch(chat_id, uid, user_mention, tracks, max_count=10)
    if cnt == 0:
        return 400, {"error": err or "Could not start group playlist."}
    return 200, {"ok": True, "queued_count": cnt}


async def _handle_quests_get(headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    from AnnieXMedia.core.party_sync import get_user_quests

    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Telegram authentication required."}
    uid = int(auth["user"]["id"])
    if await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "quests_read", 30, 60.0):
        return 429, {"error": "Too many quest requests."}
    return 200, {"ok": True, **(await get_user_quests(uid))}


async def _handle_react(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    from AnnieXMedia.core.party_sync import schedule_quest_action
    from AnnieXMedia.core.reactions import toggle_reaction

    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Telegram authentication required."}
    uid = int(auth["user"]["id"])
    if uid in BANNED_USERS or await is_banned_user(uid) or await is_gbanned_user(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "react", 40, 60.0):
        return 429, {"error": "Slow down reactions."}

    chat_id = await _parse_target_chat(body.get("chat_id"))
    kind = str(body.get("kind") or "").strip().lower()
    if not chat_id or chat_id >= 0:
        return 400, {"error": "Valid group chat ID required."}
    is_member, _can_ctrl, _title = await _is_chat_admin(chat_id, uid)
    if not is_member:
        return 403, {"error": "Must be a group member to react."}
    playing = db.get(chat_id)
    if not playing or not isinstance(playing[0], dict) or not await is_active_chat(chat_id):
        return 400, {"error": "No track currently playing in Voice Chat."}

    res = toggle_reaction(chat_id, playing[0], uid, kind)
    if not res.get("ok"):
        return 400, {"error": "Invalid mood reaction."}
    if res.get("active"):
        schedule_quest_action(uid, "vibe", _display_name(auth["user"]))
    return 200, res


async def _handle_similar(headers: Dict[str, str], body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    from AnnieXMedia.core.party_sync import is_track_blocked_for_chat
    from AnnieXMedia.core.prefetch import clean_song_title

    ctx, err_resp = await _verify_play_access(headers, body.get("chat_id"))
    if err_resp:
        return err_resp
    user, uid, chat_id = ctx
    if not _check_rate_limit(uid, "similar", 10, 60.0):
        return 429, {"error": "Please wait before queueing more similar tracks."}
    playing = db.get(chat_id)
    if not playing or not isinstance(playing[0], dict) or not await is_active_chat(chat_id):
        return 400, {"error": "Start a song first before queueing similar vibes."}
    if playing[0].get("mystery"):
        return 400, {"error": "Mystery Song Roulette is active — guess first!"}

    seed_title = clean_song_title(str(playing[0].get("title") or ""))
    existing_vids = {str(it.get("vidid") or "") for it in playing if isinstance(it, dict)}
    candidates: List[Dict[str, Any]] = []
    try:
        res = await asyncio.wait_for(VideosSearch(f"{seed_title} similar songs mix", limit=10).next(), timeout=10.0)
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
            if await is_track_blocked_for_chat(chat_id, t_title, dur_s):
                continue
            existing_vids.add(vid)
            candidates.append({"vidid": vid, "title": t_title, "duration": dur})
            if len(candidates) >= 3:
                break
    except Exception:
        candidates = []

    if not candidates:
        return 404, {"error": "Could not find fresh similar tracks right now."}

    user_mention = f"<a href='tg://user?id={uid}'>{html.escape(_display_name(user))}</a>"
    cnt, err = await enqueue_track_batch(chat_id, uid, user_mention, candidates, max_count=3)
    if cnt == 0:
        return 400, {"error": err or "Could not queue similar tracks."}
    return 200, {"ok": True, "queued_count": cnt}


async def _handle_musicdna(query_str: str, headers: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
    from AnnieXMedia.core.charts import get_arcade_profile, group_chartsdb, user_statsdb
    from AnnieXMedia.core.party_sync import rare_title_for_xp
    from AnnieXMedia.plugins.tools.social_extra import classify_music_aura

    auth = _auth_user(headers)
    if not auth:
        return 401, {"error": "Telegram authentication required."}
    uid = int(auth["user"]["id"])
    if await _is_user_banned(uid):
        return 403, {"error": "Account banned."}
    if not _check_rate_limit(uid, "dna", 30, 60.0):
        return 429, {"error": "Too many Music DNA requests."}

    params = parse_qs(query_str)
    chat_id = await _parse_target_chat((params.get("chat_id") or [""])[0])
    if chat_id and chat_id < 0:
        is_mem, _, _ = await _is_chat_admin(chat_id, uid)
        if not is_mem:
            return 403, {"error": "You must be a member of that group."}

    stat_q: Dict[str, Any] = {"user_id": uid}
    if chat_id and chat_id < 0:
        stat_q["chat_id"] = chat_id
    chart_q = {"chat_id": chat_id} if (chat_id and chat_id < 0) else {}
    u_stat_raw, arc, pl_doc_raw, top_docs = await asyncio.gather(
        user_statsdb.find_one(stat_q),
        get_arcade_profile(uid),
        playlistsdb.find_one({"user_id": uid}),
        group_chartsdb.find(chart_q).sort("plays", -1).limit(5).to_list(length=5),
    )
    u_stat = u_stat_raw or {}
    pl_doc = pl_doc_raw or {}

    saved_titles = [str(t.get("title") or "")[:64] for t in (pl_doc.get("tracks") or []) if isinstance(t, dict)]
    chart_titles = [str(d.get("title") or "")[:64] for d in top_docs if isinstance(d, dict)]
    tracks_played = int(u_stat.get("tracks_played") or 0)
    listen_min = round(float(u_stat.get("listen_sec") or 0) / 60.0, 1)
    xp = int(arc.get("xp") or 0)
    lvl = int(arc.get("level") or 1)
    aura_title, aura_sub, _rgb = classify_music_aura(saved_titles[:8] + chart_titles[:5], tracks_played, xp)
    return 200, {
        "ok": True,
        "aura_title": aura_title,
        "aura_sub": aura_sub,
        "rare_title": rare_title_for_xp(xp),
        "level": lvl,
        "xp": xp,
        "tracks_played": tracks_played,
        "listen_min": listen_min,
        "saved_count": len(saved_titles),
        "top_tracks": (saved_titles[:3] or chart_titles[:3]),
    }


async def handle_api_request(
    method: str,
    path: str,
    query_str: str,
    headers: Dict[str, str],
    body_bytes: bytes,
) -> Tuple[int, Dict[str, Any]]:
    body: Dict[str, Any] = {}
    if method == "POST":
        try:
            parsed = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
            if not isinstance(parsed, dict):
                return 400, {"error": "JSON object body expected."}
            body = parsed
        except Exception:
            return 400, {"error": "Invalid JSON body."}

    if path == "/api/overview" and method == "GET":
        return await _handle_overview(headers)
    if path == "/api/search" and method == "GET":
        return await _handle_search(query_str, headers)
    if path == "/api/play" and method == "POST":
        return await _handle_play(headers, body)
    if path == "/api/radio" and method == "POST":
        return await _handle_radio(headers, body)
    if path == "/api/control" and method == "POST":
        return await _handle_control(headers, body)
    if path == "/api/lyrics" and method == "GET":
        return await _handle_lyrics(query_str, headers)
    if path == "/api/playlists" and method == "GET":
        return await _handle_playlists_get(headers)
    if path == "/api/playlists/save" and method == "POST":
        return await _handle_playlist_save(headers, body)
    if path == "/api/playlists/delete" and method == "POST":
        return await _handle_playlist_delete(headers, body)
    if path == "/api/playlists/play" and method == "POST":
        return await _handle_playlist_play(headers, body)
    if path == "/api/gplaylist" and method == "GET":
        return await _handle_gplaylist_get(query_str, headers)
    if path == "/api/gplaylist/add" and method == "POST":
        return await _handle_gplaylist_add(headers, body)
    if path == "/api/gplaylist/play" and method == "POST":
        return await _handle_gplaylist_play(headers, body)
    if path == "/api/quests" and method == "GET":
        return await _handle_quests_get(headers)
    if path == "/api/react" and method == "POST":
        return await _handle_react(headers, body)
    if path == "/api/similar" and method == "POST":
        return await _handle_similar(headers, body)
    if path == "/api/musicdna" and method == "GET":
        return await _handle_musicdna(query_str, headers)
    if path == "/api/telemetry" and method == "GET":
        return await _handle_telemetry(headers)
    if path == "/api/telemetry/action" and method == "POST":
        return await _handle_telemetry_action(headers, body)
    if path == "/api/games/leaderboard" and method == "GET":
        params = parse_qs(query_str)
        game = (params.get("game") or ["beats"])[0]
        auth = _auth_user(headers)
        uid = int(auth["user"]["id"]) if auth else None
        if not uid and (lt := (params.get("launch") or [""])[0]):
            if lp := verify_game_launch(lt):
                uid = int(lp["user_id"])
        rl_key = uid or headers.get("x-client-ip") or "anon"
        if not _check_rate_limit(rl_key, "lb_read", 40, 60.0):
            return 429, {"error": "Too many leaderboard requests."}
        return 200, await get_leaderboard_data(game, limit=15, user_id=uid)
    if path == "/api/games/score" and method == "POST":
        return await _handle_game_score(headers, body)

    return 404, {"error": "API endpoint not found."}
