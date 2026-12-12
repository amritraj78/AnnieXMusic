# Authored By Certified Coders © 2025
"""Shared Live Mood Reactions state for Now-Playing Telegram cards & Mini App."""
import hashlib
from typing import Any, Dict, Optional, Set, Tuple

REACTION_SPECS: tuple[tuple[str, str, str], ...] = (
    ("fire", "🔥", "On Fire!"),
    ("dance", "💃", "Vibe Dance!"),
    ("feels", "😭", "Right in the Feels!"),
    ("mindblown", "🤯", "Mind Blown!"),
)
REACTION_KEYS = {k for k, _e, _l in REACTION_SPECS}

# {(vc_chat_id, track_key): {reaction_key: {user_ids}}}
_REACTIONS: Dict[Tuple[int, str], Dict[str, Set[int]]] = {}


def reaction_track_key(track: Optional[Dict[str, Any]]) -> str:
    """Stable short key identifying the current track for reaction aggregation."""
    if not isinstance(track, dict):
        return ""
    vid = str(track.get("vidid") or "").strip()
    if vid and vid not in ("telegram", "soundcloud", "file", "index", "live", "None"):
        return vid[:48]
    title = str(track.get("title") or "").strip().lower()
    if not title:
        return ""
    return "t_" + hashlib.sha1(title.encode("utf-8", errors="ignore")).hexdigest()[:12]


def get_reaction_counts(vc_chat_id: int, track: Optional[Dict[str, Any]]) -> Dict[str, int]:
    tkey = reaction_track_key(track)
    if not tkey:
        return {k: 0 for k, _e, _l in REACTION_SPECS}
    bucket = _REACTIONS.get((int(vc_chat_id), tkey)) or {}
    return {k: len(bucket.get(k) or ()) for k, _e, _l in REACTION_SPECS}


def toggle_reaction(
    vc_chat_id: int,
    track: Optional[Dict[str, Any]],
    user_id: int,
    kind: str,
) -> Dict[str, Any]:
    """Toggle or switch a user's live mood reaction on the currently playing track."""
    kind = str(kind or "").strip().lower()
    if kind not in REACTION_KEYS or not isinstance(track, dict) or not user_id:
        return {"ok": False, "active": None, "counts": get_reaction_counts(vc_chat_id, track)}

    tkey = reaction_track_key(track)
    if not tkey:
        return {"ok": False, "active": None, "counts": {k: 0 for k, _e, _l in REACTION_SPECS}}

    bkey = (int(vc_chat_id), tkey)
    if len(_REACTIONS) > 1024:
        for old_k in list(_REACTIONS.keys())[:256]:
            _REACTIONS.pop(old_k, None)

    bucket = _REACTIONS.setdefault(bkey, {k: set() for k, _e, _l in REACTION_SPECS})
    already_same = user_id in bucket[kind]
    for rk in REACTION_KEYS:
        bucket[rk].discard(user_id)
    active: Optional[str] = None
    if not already_same:
        bucket[kind].add(user_id)
        active = kind

    return {
        "ok": True,
        "active": active,
        "counts": {k: len(bucket.get(k) or ()) for k, _e, _l in REACTION_SPECS},
    }


def clear_chat_reactions(vc_chat_id: int) -> None:
    """Drop stale reaction buckets for a stopped/cleared Voice Chat."""
    cid = int(vc_chat_id)
    for k in [key for key in _REACTIONS if key[0] == cid]:
        _REACTIONS.pop(k, None)
