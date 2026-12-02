# Authored By Certified Coders © 2025
import asyncio
import json
import os
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from config import COOKIE_URL
from AnnieXMedia.core.security import fetch_url_limited

COOKIE_PATH = Path("AnnieXMedia/assets/cookies.txt")
_NETSCAPE_HEADERS = ("# Netscape", "# HTTP Cookie File")
_COOKIE_VALID_CACHE: dict = {"key": None, "ok": False}


def is_valid_cookie_file(path: Path | str = COOKIE_PATH) -> bool:
    """Return True only if path exists, exceeds minimum size, and looks like Netscape cookies."""
    try:
        if not path:
            return False
        target = path if isinstance(path, Path) else Path(path)
        st = target.stat() if target.is_file() else None
        if st is None or st.st_size <= 50:
            if target == COOKIE_PATH:
                _COOKIE_VALID_CACHE.update({"key": None, "ok": False})
            return False
        cache_key = (st.st_mtime_ns, st.st_size)
        if target == COOKIE_PATH and _COOKIE_VALID_CACHE.get("key") == cache_key:
            return bool(_COOKIE_VALID_CACHE.get("ok"))
        content = target.read_text(encoding="utf-8", errors="ignore").lstrip()
        ok = content.startswith(_NETSCAPE_HEADERS) and any(
            len(line.strip().split("\t")) >= 7 and not line.lstrip().startswith("#")
            for line in content.splitlines()
        )
        if target == COOKIE_PATH:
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


async def fetch_and_store_cookies():
    if not COOKIE_URL:
        if is_valid_cookie_file(COOKIE_PATH):
            return
        raise EnvironmentError("⚠️ ᴄᴏᴏᴋɪᴇ_ᴜʀʟ ɴᴏᴛ sᴇᴛ ɪɴ ᴇɴᴠ.")

    raw_url = resolve_raw_cookie_url(COOKIE_URL)

    ok, status_code, err_or_url, body = await fetch_url_limited(
        raw_url,
        max_bytes=2 * 1024 * 1024,
        max_redirects=5,
        timeout=15.0,
        headers={"User-Agent": "annie-cookie-fetcher/1.0"},
    )
    if not ok or status_code >= 400:
        raise ConnectionError(f"⚠️ ᴄᴀɴ'ᴛ ꜰᴇᴛᴄʜ ᴄᴏᴏᴋɪᴇs:\n{err_or_url} (HTTP {status_code})")

    raw_text = body.decode("utf-8", errors="replace").strip()
    cookies = raw_text

    # If the response was JSON (e.g. from batbin API), extract the content field
    try:
        data = json.loads(raw_text)
        if isinstance(data, dict):
            for key in ("content", "data", "paste", "text"):
                if key in data and isinstance(data[key], str):
                    cookies = data[key].strip()
                    break
    except Exception:
        pass

    if not cookies.lstrip().startswith(_NETSCAPE_HEADERS):
        raise ValueError("⚠️ ɪɴᴠᴀʟɪᴅ ᴄᴏᴏᴋɪᴇ ꜰᴏʀᴍᴀᴛ. ɴᴇᴇᴅs ɴᴇᴛsᴄᴀᴘᴇ ꜰᴏʀᴍᴀᴛ.")

    if len(cookies) < 100:
        raise ValueError("⚠️ ᴄᴏᴏᴋɪᴇ ᴄᴏɴᴛᴇɴᴛ ᴛᴏᴏ sʜᴏʀᴛ. ᴘᴏssɪʙʟʏ ɪɴᴠᴀʟɪᴅ.")

    def _write_cookies():
        COOKIE_PATH.parent.mkdir(parents=True, exist_ok=True)
        part_path = COOKIE_PATH.with_suffix(".txt.part")
        part_path.write_text(cookies, encoding="utf-8")
        os.replace(part_path, COOKIE_PATH)

    try:
        await asyncio.to_thread(_write_cookies)
    except Exception as e:
        raise IOError(f"⚠️ ғᴀɪʟᴇᴅ ᴛᴏ sᴀᴠᴇ ᴄᴏᴏᴋɪᴇs: {e}")
