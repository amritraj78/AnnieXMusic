# Authored By Certified Coders © 2025
"""Shared LRCLIB synced & plain lyrics fetcher with duration-distance matching."""
import json
import re
import time
from typing import Any, Dict, List, Tuple
from urllib.parse import quote

import config
from AnnieXMedia import app
from AnnieXMedia.core.prefetch import clean_song_title
from AnnieXMedia.utils.security import fetch_url_limited

_LRC_LINE_RE = re.compile(r"^\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]\s*(.*)$")
_LYRICS_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}


def _pick_best_candidate(items: list, target_sec: int) -> Dict[str, Any] | None:
    valid = [
        it for it in items
        if isinstance(it, dict) and (it.get("syncedLyrics") or it.get("plainLyrics"))
    ]
    if not valid:
        return None
    if target_sec <= 0:
        return next((it for it in valid if it.get("syncedLyrics")), valid[0])

    def _score(it: Dict[str, Any]) -> tuple[int, float]:
        has_sync = 0 if it.get("syncedLyrics") else 1
        try:
            d = float(it.get("duration") or target_sec)
        except (TypeError, ValueError):
            d = float(target_sec)
        return (has_sync, abs(d - float(target_sec)))

    valid.sort(key=_score)
    return valid[0]


async def fetch_lyrics_data(raw_title: str, target_sec: int = 0) -> Dict[str, Any]:
    """Fetch synced & plain lyrics from LRCLIB matched cleanly to title & track duration."""
    cleaned = clean_song_title(raw_title)
    dur_bucket = max(0, int(target_sec or 0)) // 10
    cache_key = f"{cleaned.lower()}::{dur_bucket}"
    now = time.time()
    if cached := _LYRICS_CACHE.get(cache_key):
        if now - cached[0] < 3600:
            return cached[1]
        _LYRICS_CACHE.pop(cache_key, None)

    bot_un = getattr(app, "username", None) or config.BOT_USERNAME
    url = f"https://lrclib.net/api/search?q={quote(cleaned)}"
    ok, status, _, body_bytes = await fetch_url_limited(
        url,
        max_bytes=512 * 1024,
        timeout=6.0,
        headers={"User-Agent": f"AnnieXMusic/2.0 (https://t.me/{bot_un})"},
    )
    if not ok or status >= 400 or not body_bytes:
        return {"ok": True, "found": False, "title": cleaned, "lines": [], "plain": ""}

    try:
        items = json.loads(body_bytes.decode("utf-8", errors="ignore"))
    except Exception:
        items = []

    best = _pick_best_candidate(items, target_sec) if isinstance(items, list) else None
    if not best:
        res = {"ok": True, "found": False, "title": cleaned, "lines": [], "plain": ""}
        if len(_LYRICS_CACHE) >= 256:
            _LYRICS_CACHE.pop(next(iter(_LYRICS_CACHE)), None)
        _LYRICS_CACHE[cache_key] = (now, res)
        return res

    synced_raw = str(best.get("syncedLyrics") or "")
    lines: List[Dict[str, Any]] = []
    for raw_ln in synced_raw.splitlines():
        m = _LRC_LINE_RE.match(raw_ln.strip())
        if not m:
            continue
        mins = int(m.group(1))
        secs = int(m.group(2))
        frac_str = m.group(3) or "0"
        frac = int(frac_str) / (10 ** len(frac_str))
        txt = m.group(4).strip()
        if txt:
            lines.append({"time_sec": round(mins * 60 + secs + frac, 2), "text": txt})

    plain_raw = str(best.get("plainLyrics") or "").strip()
    if not plain_raw and lines:
        plain_raw = "\n".join(x["text"] for x in lines)

    res = {
        "ok": True,
        "found": bool(lines or plain_raw),
        "title": str(best.get("trackName") or cleaned),
        "artist": str(best.get("artistName") or ""),
        "synced": bool(lines),
        "lines": lines[:200],
        "plain": plain_raw[:6000],
    }
    if len(_LYRICS_CACHE) >= 256:
        _LYRICS_CACHE.pop(next(iter(_LYRICS_CACHE)), None)
    _LYRICS_CACHE[cache_key] = (now, res)
    return res
