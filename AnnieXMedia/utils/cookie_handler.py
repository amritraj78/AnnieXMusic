# Authored By Certified Coders © 2025
import asyncio
import contextlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

from config import COOKIE_URL
from AnnieXMedia.core.security import fetch_url_limited

COOKIE_PATH = Path("AnnieXMedia/assets/cookies.txt")
_NETSCAPE_HEADERS = ("# Netscape", "# HTTP Cookie File")
_COOKIE_CACHE_LOCK = threading.Lock()
_COOKIE_VALID_CACHE: dict = {"key": None, "ok": False}
_MAX_COOKIE_BYTES = 512 * 1024


def validate_cookie_text(raw_text: str) -> tuple[str, Dict[str, Any]]:
    """Extract JSON payload if wrapped, verify Netscape cookie syntax, and summarize domains."""
    cookies = (raw_text or "").strip()
    if len(cookies.encode("utf-8", errors="ignore")) > _MAX_COOKIE_BYTES:
        raise ValueError("⚠️ Cookie file exceeds 512KB safety cap.")

    try:
        data = json.loads(cookies)
        if isinstance(data, dict):
            for key in ("content", "data", "paste", "text", "cookies"):
                if key in data and isinstance(data[key], str):
                    cookies = data[key].strip()
                    break
    except Exception:
        pass

    lines = cookies.splitlines()
    if not cookies.lstrip().startswith(_NETSCAPE_HEADERS):
        # Auto-prepend Netscape header if valid 7-column cookie rows exist (e.g. direct table paste)
        has_rows = any(len(ln.strip().split("\t")) >= 7 and not ln.lstrip().startswith("#") for ln in lines)
        if not has_rows:
            raise ValueError("⚠️ ɪɴᴠᴀʟɪᴅ ᴄᴏᴏᴋɪᴇ ꜰᴏʀᴍᴀᴛ. ɴᴇᴇᴅs ɴᴇᴛsᴄᴀᴘᴇ ꜰᴏʀᴍᴀᴛ.")
        cookies = "# Netscape HTTP Cookie File\n" + cookies
        lines = cookies.splitlines()

    if len(cookies) < 100:
        raise ValueError("⚠️ ᴄᴏᴏᴋɪᴇ ᴄᴏɴᴛᴇɴᴛ ᴛᴏᴏ sʜᴏʀᴛ. ᴘᴏssɪʙʟʏ ɪɴᴠᴀʟɪᴅ.")

    rows = 0
    yt_rows = 0
    domains = set()
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        cols = s.split("\t")
        if len(cols) >= 7:
            rows += 1
            dom = cols[0].lstrip(".").lower()
            domains.add(dom)
            if "youtube.com" in dom or "google.com" in dom or "youtu.be" in dom:
                yt_rows += 1

    if rows == 0:
        raise ValueError("⚠️ No valid 7-column cookie entries found inside file.")

    return cookies + "\n", {
        "rows": rows,
        "youtube_rows": yt_rows,
        "domains": sorted(domains)[:8],
        "size_bytes": len(cookies.encode("utf-8", errors="ignore")),
    }


def _write_cookies_sync(cookies: str) -> None:
    COOKIE_PATH.parent.mkdir(parents=True, exist_ok=True)
    part_path = COOKIE_PATH.with_suffix(".txt.part")
    part_path.write_text(cookies, encoding="utf-8")
    with contextlib.suppress(OSError):
        os.chmod(part_path, 0o600)
    os.replace(part_path, COOKIE_PATH)
    with _COOKIE_CACHE_LOCK:
        _COOKIE_VALID_CACHE.update({"key": None, "ok": False})


async def save_cookies_persistent(raw_text: str, *, source: str = "bot_cmd") -> Dict[str, Any]:
    """Validate, write local cookies.txt, persist into private Mongo collection, and reset YT block."""
    cookies, meta = validate_cookie_text(raw_text)
    await asyncio.to_thread(_write_cookies_sync, cookies)

    db_saved = False
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.mongo import mongodb

        await mongodb.bot_cookies.update_one(
            {"_id": "youtube_cookies"},
            {
                "$set": {
                    "content": cookies,
                    "source": str(source)[:40],
                    "rows": meta["rows"],
                    "youtube_rows": meta["youtube_rows"],
                    "updated_at": int(time.time()),
                }
            },
            upsert=True,
        )
        db_saved = True

    with contextlib.suppress(Exception):
        from AnnieXMedia.utils.downloader import clear_yt_bot_cooldown

        clear_yt_bot_cooldown()

    return {**meta, "db_saved": db_saved, "source": source}


async def load_cookies_from_db() -> Optional[Dict[str, Any]]:
    """Restore persisted Netscape cookies from MongoDB after container rotation."""
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.mongo import mongodb

        doc = await mongodb.bot_cookies.find_one({"_id": "youtube_cookies"})
        if doc and isinstance(doc.get("content"), str) and doc["content"].strip():
            cookies, meta = validate_cookie_text(doc["content"])
            await asyncio.to_thread(_write_cookies_sync, cookies)
            return {
                **meta,
                "source": str(doc.get("source") or "mongodb"),
                "updated_at": int(doc.get("updated_at") or 0),
            }
    return None


async def clear_persistent_cookies() -> bool:
    """Remove local cookies.txt and clear private MongoDB cookie document."""
    def _rm_local() -> bool:
        with contextlib.suppress(OSError):
            if COOKIE_PATH.is_file():
                COOKIE_PATH.unlink()
                return True
        return False

    removed_local = await asyncio.to_thread(_rm_local)
    with _COOKIE_CACHE_LOCK:
        _COOKIE_VALID_CACHE.update({"key": None, "ok": False})
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.mongo import mongodb

        res = await mongodb.bot_cookies.delete_one({"_id": "youtube_cookies"})
        return removed_local or bool(getattr(res, "deleted_count", 0))
    return removed_local


def is_valid_cookie_file(path: Path | str = COOKIE_PATH) -> bool:
    """Return True only if path exists, exceeds minimum size, and looks like Netscape cookies."""
    try:
        if not path:
            return False
        target = path if isinstance(path, Path) else Path(path)
        st = target.stat() if target.is_file() else None
        if st is None or st.st_size <= 50:
            if target == COOKIE_PATH:
                with _COOKIE_CACHE_LOCK:
                    _COOKIE_VALID_CACHE.update({"key": None, "ok": False})
            return False
        cache_key = (st.st_mtime_ns, st.st_size)
        if target == COOKIE_PATH:
            with _COOKIE_CACHE_LOCK:
                if _COOKIE_VALID_CACHE.get("key") == cache_key:
                    return bool(_COOKIE_VALID_CACHE.get("ok"))
        content = target.read_text(encoding="utf-8", errors="ignore").lstrip()
        ok = content.startswith(_NETSCAPE_HEADERS) and any(
            len(line.strip().split("\t")) >= 7 and not line.lstrip().startswith("#")
            for line in content.splitlines()
        )
        if target == COOKIE_PATH:
            with _COOKIE_CACHE_LOCK:
                _COOKIE_VALID_CACHE.update({"key": cache_key, "ok": ok})
        return ok
    except OSError:
        return False


def get_valid_cookie_file() -> Optional[str]:
    """Return string cookie path when valid, else None so yt-dlp never loads empty/corrupt cookies."""
    return str(COOKIE_PATH) if is_valid_cookie_file(COOKIE_PATH) else None


def _extract_paste_id(url: str) -> str:
    path = urlsplit(url).path.rstrip("/")
    parts = [p for p in path.split("/") if p]
    return parts[-1] if parts else ""


def resolve_raw_cookie_url(url: str) -> str:
    url = (url or "").strip()
    split = urlsplit(url)
    host = (split.hostname or "").lower()
    low_path = split.path.lower()

    if host in ("pastebin.com", "www.pastebin.com") and "/raw/" not in low_path:
        paste_id = _extract_paste_id(url)
        return f"https://pastebin.com/raw/{paste_id}" if paste_id else url

    if host in ("batbin.me", "www.batbin.me"):
        if "/api/v2/paste/" in low_path:
            return url
        paste_id = _extract_paste_id(url)
        return f"https://batbin.me/api/v2/paste/{paste_id}" if paste_id else url

    return url


async def fetch_and_store_cookies() -> str:
    """Load cookies from local file, MongoDB persistence, or COOKIE_URL; return source status."""
    if not COOKIE_URL:
        if await asyncio.to_thread(is_valid_cookie_file, COOKIE_PATH):
            return "local"
        if await load_cookies_from_db():
            return "mongodb"
        return "unset"

    raw_url = resolve_raw_cookie_url(COOKIE_URL)

    ok, status_code, err_or_url, body = await fetch_url_limited(
        raw_url,
        max_bytes=2 * 1024 * 1024,
        max_redirects=5,
        timeout=15.0,
        headers={"User-Agent": "annie-cookie-fetcher/1.0"},
    )
    if not ok or status_code >= 400:
        if await load_cookies_from_db():
            return "mongodb"
        raise ConnectionError(f"⚠️ ᴄᴀɴ'ᴛ ꜰᴇᴛᴄʜ ᴄᴏᴏᴋɪᴇs:\n{err_or_url} (HTTP {status_code})")

    raw_text = body.decode("utf-8", errors="replace").strip()
    try:
        await save_cookies_persistent(raw_text, source="cookie_url")
        return "cookie_url"
    except ValueError:
        raise
    except Exception as e:
        raise IOError(f"⚠️ ғᴀɪʟᴇᴅ ᴛᴏ sᴀᴠᴇ ᴄᴏᴏᴋɪᴇs: {e}")
