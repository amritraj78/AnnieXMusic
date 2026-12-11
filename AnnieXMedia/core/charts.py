# Authored By Certified Coders © 2025
"""Group Top Charts, Track Vibe/Likes, Music Wrapped Stats & Arcade XP/Streak Progression."""
import asyncio
import contextlib
import hashlib
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.core.party_sync import rare_title_for_xp, schedule_quest_action
from AnnieXMedia.core.tasks import spawn_task

group_chartsdb = mongodb.group_charts
user_statsdb = mongodb.user_stats
arcade_profilesdb = mongodb.arcade_profiles

_DEDUP_PLAY_TS: Dict[tuple[int, str], float] = {}
_TRACK_LIKE_CACHE: Dict[tuple[int, str, int], float] = {}
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


def _clean_plain_name(raw: str, fallback: str = "Listener") -> str:
    txt = _TAG_STRIP_RE.sub("", str(raw or "")).strip()
    return (txt[:48] or fallback)


def _canonical_track_key(track: Dict[str, Any]) -> str:
    vid = str(track.get("vidid") or "").strip()
    if vid and vid not in ("telegram", "file", "index", "live", "None"):
        return vid[:48]
    title = str(track.get("title") or "").strip().lower()
    return "t_" + hashlib.sha1(title.encode("utf-8", errors="ignore")).hexdigest()[:12]


async def record_track_play_stats(chat_id: int, track: Optional[Dict[str, Any]]) -> None:
    """Persist play counts and listening seconds for /toptracks and /wrapped."""
    if not chat_id or not isinstance(track, dict):
        return
    title = str(track.get("title") or "").strip()[:120]
    if not title:
        return
    vid = _canonical_track_key(track)
    now = time.time()
    dkey = (int(chat_id), vid)
    if (now - _DEDUP_PLAY_TS.get(dkey, 0.0)) < 20.0:
        return
    if len(_DEDUP_PLAY_TS) > 4096:
        _DEDUP_PLAY_TS.clear()
    _DEDUP_PLAY_TS[dkey] = now

    dur_label = str(track.get("dur") or "0:00")[:16]
    dur_sec = max(0, min(int(track.get("seconds") or 0), 3600))
    now_int = int(now)

    with contextlib.suppress(Exception):
        await group_chartsdb.update_one(
            {"chat_id": int(chat_id), "vidid": vid},
            {
                "$inc": {"plays": 1},
                "$set": {
                    "title": title,
                    "dur": dur_label,
                    "streamtype": str(track.get("streamtype") or "audio")[:16],
                    "last_played_at": now_int,
                },
                "$setOnInsert": {"likes": 0, "liked_by": []},
            },
            upsert=True,
        )

    uid = 0
    with contextlib.suppress(TypeError, ValueError):
        uid = int(track.get("user_id") or 0)
    if uid > 0:
        uname = _clean_plain_name(str(track.get("by") or ""), fallback=f"User {uid}")
        with contextlib.suppress(Exception):
            await user_statsdb.update_one(
                {"chat_id": int(chat_id), "user_id": uid},
                {
                    "$inc": {"tracks_played": 1, "listen_sec": dur_sec or 180},
                    "$set": {"name": uname, "last_active": now_int},
                },
                upsert=True,
            )


def schedule_record_play(chat_id: int, track: Optional[Dict[str, Any]]) -> None:
    if not chat_id or not isinstance(track, dict):
        return
    with contextlib.suppress(RuntimeError):
        asyncio.get_running_loop()
        spawn_task(record_track_play_stats(chat_id, track), name=f"chart_rec_{chat_id}")


async def toggle_track_vibe(chat_id: int, track: Optional[Dict[str, Any]], user_id: int) -> Dict[str, Any]:
    """Toggle ❤️ Vibe like on the currently playing track in this chat."""
    if not chat_id or not isinstance(track, dict) or not user_id:
        return {"liked": False, "likes": 0, "plays": 0}
    vid = _canonical_track_key(track)
    title = str(track.get("title") or "Track")[:120]
    dur = str(track.get("dur") or "0:00")[:16]
    uid = int(user_id)
    now_int = int(time.time())

    doc = await group_chartsdb.find_one({"chat_id": int(chat_id), "vidid": vid})
    liked_by = list((doc or {}).get("liked_by") or []) if isinstance(doc, dict) else []
    if uid in liked_by:
        liked = False
        await group_chartsdb.update_one(
            {"chat_id": int(chat_id), "vidid": vid},
            {"$pull": {"liked_by": uid}, "$inc": {"likes": -1}},
        )
        new_likes = max(0, int((doc or {}).get("likes") or len(liked_by)) - 1)
    else:
        liked = True
        await group_chartsdb.update_one(
            {"chat_id": int(chat_id), "vidid": vid},
            {
                "$addToSet": {"liked_by": uid},
                "$inc": {"likes": 1},
                "$set": {"title": title, "dur": dur, "last_played_at": now_int},
                "$setOnInsert": {"plays": 1},
            },
            upsert=True,
        )
        new_likes = max(1, int((doc or {}).get("likes") or len(liked_by)) + 1)

    plays = int((doc or {}).get("plays") or 1)
    return {"liked": liked, "likes": new_likes, "plays": plays, "title": title}


async def get_group_top_tracks(chat_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    """Return top played & vibed tracks for a group."""
    docs: List[Dict[str, Any]] = []
    with contextlib.suppress(Exception):
        cursor = group_chartsdb.find({"chat_id": int(chat_id)}).sort([("plays", -1), ("likes", -1)]).limit(max(1, limit * 2))
        async for doc in cursor:
            docs.append(doc)
    docs.sort(key=lambda d: (int(d.get("plays") or 0) + int(d.get("likes") or 0) * 2), reverse=True)
    return docs[:limit]


async def get_wrapped_summary(chat_id: int, user_id: int) -> Dict[str, Any]:
    """Build Group & User Music Wrapped summary alongside Arcade XP/streak."""
    top_tracks = await get_group_top_tracks(chat_id, limit=5)
    total_plays = sum(int(d.get("plays") or 0) for d in top_tracks)
    total_likes = sum(int(d.get("likes") or 0) for d in top_tracks)

    group_tracks = 0
    group_sec = 0
    top_dj: Optional[Dict[str, Any]] = None
    user_doc: Optional[Dict[str, Any]] = None
    with contextlib.suppress(Exception):
        # Gather full group chart count cleanly
        all_charts = group_chartsdb.find({"chat_id": int(chat_id)}, projection={"plays": 1, "likes": 1}).limit(500)
        gp, gl = 0, 0
        async for ch in all_charts:
            gp += int(ch.get("plays") or 0)
            gl += int(ch.get("likes") or 0)
        total_plays = max(total_plays, gp)
        total_likes = max(total_likes, gl)

        djs = user_statsdb.find({"chat_id": int(chat_id)}).sort([("tracks_played", -1)]).limit(100)
        async for u in djs:
            group_tracks += int(u.get("tracks_played") or 0)
            group_sec += int(u.get("listen_sec") or 0)
            if top_dj is None:
                top_dj = u
            if user_id and int(u.get("user_id") or 0) == int(user_id):
                user_doc = u

    arc = await get_arcade_profile(user_id) if user_id else {"xp": 0, "level": 1, "streak_days": 0, "games_played": 0, "quiz_wins": 0}
    return {
        "top_tracks": top_tracks,
        "group_plays": max(total_plays, group_tracks),
        "group_likes": total_likes,
        "group_minutes": round(group_sec / 60.0, 1),
        "top_dj": top_dj,
        "user_tracks": int((user_doc or {}).get("tracks_played") or 0),
        "user_minutes": round(float((user_doc or {}).get("listen_sec") or 0) / 60.0, 1),
        "arcade": arc,
    }


def _xp_to_level(xp: int) -> int:
    # Smooth curve: Lv1=0+, Lv2=100+, Lv3=250+, Lv4=450+...
    lvl = 1
    req = 100
    rem = max(0, int(xp))
    while rem >= req and lvl < 99:
        rem -= req
        lvl += 1
        req += 50
    return lvl


async def get_arcade_profile(user_id: int) -> Dict[str, Any]:
    if not user_id:
        return {"xp": 0, "level": 1, "streak_days": 0, "games_played": 0, "quiz_wins": 0}
    doc = None
    with contextlib.suppress(Exception):
        doc = await arcade_profilesdb.find_one({"user_id": int(user_id)})
    xp = int((doc or {}).get("xp") or 0)
    return {
        "xp": xp,
        "level": _xp_to_level(xp),
        "title": rare_title_for_xp(xp),
        "streak_days": int((doc or {}).get("streak_days") or 0),
        "games_played": int((doc or {}).get("games_played") or 0),
        "quiz_wins": int((doc or {}).get("quiz_wins") or 0),
        "last_play_day": str((doc or {}).get("last_play_day") or ""),
    }


async def update_arcade_profile(
    user_id: int,
    name: str,
    game: str,
    score: int,
    *,
    is_new_best: bool = False,
    quiz_win: bool = False,
) -> Dict[str, Any]:
    """Update Arcade XP, level, and UTC daily streak across games & /quiz."""
    if not user_id:
        return {"xp": 0, "level": 1, "streak_days": 0, "games_played": 0, "quiz_wins": 0, "xp_gained": 0}

    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    yesterday = datetime.fromtimestamp(now.timestamp() - 86400, timezone.utc).strftime("%Y-%m-%d")

    doc = None
    with contextlib.suppress(Exception):
        doc = await arcade_profilesdb.find_one({"user_id": int(user_id)})

    prev_day = str((doc or {}).get("last_play_day") or "")
    cur_streak = int((doc or {}).get("streak_days") or 0)
    if prev_day == today:
        next_streak = max(1, cur_streak)
    elif prev_day == yesterday:
        next_streak = max(1, cur_streak) + 1
    else:
        next_streak = 1

    base_xp = max(5, min(int(score) // 10, 120))
    bonus_xp = (25 if is_new_best else 0) + (30 if quiz_win else 0) + (10 if prev_day != today else 0)
    xp_gained = base_xp + bonus_xp
    prev_xp = int((doc or {}).get("xp") or 0)
    new_xp = prev_xp + xp_gained

    with contextlib.suppress(Exception):
        await arcade_profilesdb.update_one(
            {"user_id": int(user_id)},
            {
                "$set": {
                    "name": _clean_plain_name(name, fallback=f"Player {user_id}"),
                    "last_game": str(game)[:24],
                    "last_play_day": today,
                    "streak_days": next_streak,
                    "xp": new_xp,
                    "updated_at": int(now.timestamp()),
                },
                "$inc": {"games_played": 1, "quiz_wins": 1 if quiz_win else 0},
            },
            upsert=True,
        )

    if game not in ("quest", "quiz", "battle"):
        schedule_quest_action(int(user_id), "arcade", name)
    elif quiz_win:
        schedule_quest_action(int(user_id), "quiz", name)

    return {
        "xp": new_xp,
        "xp_gained": xp_gained,
        "level": _xp_to_level(new_xp),
        "title": rare_title_for_xp(new_xp),
        "streak_days": next_streak,
        "games_played": int((doc or {}).get("games_played") or 0) + 1,
        "quiz_wins": int((doc or {}).get("quiz_wins") or 0) + (1 if quiz_win else 0),
    }
