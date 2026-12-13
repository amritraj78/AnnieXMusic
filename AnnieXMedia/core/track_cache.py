# Authored By Certified Coders © 2025
"""Telegram file_id + MongoDB persistent track cache for sub-second repeat playback."""
import asyncio
import contextlib
import hashlib
import os
import re
import time
from typing import Any, Dict, Optional

from pyrogram.errors import BadRequest, FloodWait

import config
from AnnieXMedia.core.dir import DOWNLOAD_DIR
from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.core.security import redact_secrets, safe_path_under, sanitize_ext
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.formatters import check_duration, seconds_to_min, time_to_seconds

log = LOGGER(__name__)

track_cachedb = mongodb.track_cache
_YOUTUBE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")
_PROVIDER_ID_RE = re.compile(r"^(?:sc|jio|url|sp)_[a-f0-9]{10,16}$")
_MAX_TG_CACHE_BYTES = 49 * 1024 * 1024  # Keep safely under Bot API 50MB upload cap
_MEM_CACHE_MAX = 1024

_mem_cache: Dict[str, Dict[str, Any]] = {}
_pinned_paths: Dict[str, int] = {}
_tg_inflight: Dict[str, asyncio.Future] = {}
_inflight_lock = asyncio.Lock()
_uploading_keys: set[str] = set()
_bg_tasks: set[asyncio.Task] = set()

stats: Dict[str, int] = {
    "disk_hits": 0,
    "tg_hits": 0,
    "uploads": 0,
    "misses": 0,
    "upload_errors": 0,
    "download_errors": 0,
}
_last_cache_error: str = ""


def get_last_cache_error() -> str:
    """Return the most recent redacted Telegram/MongoDB track cache error, if any."""
    return _last_cache_error


def _record_cache_error(prefix: str, exc: BaseException | str, key_stat: str) -> None:
    global _last_cache_error
    stats[key_stat] = int(stats.get(key_stat, 0)) + 1
    msg = redact_secrets(f"{prefix}: {exc}")[:160]
    _last_cache_error = msg
    log.warning(msg)


def _cache_key(vidid: str, is_video: bool) -> str:
    return f"{vidid}:{'video' if is_video else 'audio'}"


def make_url_cache_id(prefix: str, target: str) -> str:
    """Build a canonical ASCII cache ID for non-YouTube tracks (SoundCloud/Spotify/URL)."""
    pfx = (prefix or "url").strip().lower()
    if pfx not in ("sc", "jio", "url", "sp"):
        pfx = "url"
    digest = hashlib.sha1(str(target or "").encode("utf-8", errors="ignore")).hexdigest()[:12]
    return f"{pfx}_{digest}"


def is_valid_cache_id(vidid: str) -> bool:
    """Return True for valid 11-char YouTube IDs or canonical provider cache IDs."""
    token = str(vidid or "").strip()
    return bool(token and (_YOUTUBE_ID_RE.match(token) or _PROVIDER_ID_RE.match(token)))


def is_valid_vidid(vidid: str) -> bool:
    return is_valid_cache_id(vidid)


def _norm_pin(path: str) -> str:
    return os.path.realpath(path) if path else ""


def pin_path(path: str) -> None:
    key = _norm_pin(path)
    if not key:
        return
    _pinned_paths[key] = _pinned_paths.get(key, 0) + 1


def unpin_path(path: str) -> bool:
    """Decrement pin refcount; return True if now unpinned (safe for caller cleanup)."""
    key = _norm_pin(path)
    if not key:
        return True
    cur = _pinned_paths.get(key, 0)
    if cur <= 1:
        _pinned_paths.pop(key, None)
        return True
    _pinned_paths[key] = cur - 1
    return False


def is_path_pinned(path: str) -> bool:
    key = _norm_pin(path)
    return bool(key and _pinned_paths.get(key, 0) > 0)


def snapshot_pinned_paths() -> set[str]:
    """Return an immutable snapshot of currently pinned file paths."""
    return {k for k, v in list(_pinned_paths.items()) if v > 0}


def trim_mem_cache(max_entries: int = 256) -> int:
    """Bound in-memory track metadata cache to reduce RAM footprint."""
    removed = 0
    while len(_mem_cache) > max(0, max_entries):
        _mem_cache.pop(next(iter(_mem_cache)), None)
        removed += 1
    return removed


def _remember(key: str, doc: Dict[str, Any]) -> None:
    if len(_mem_cache) >= _MEM_CACHE_MAX:
        _mem_cache.pop(next(iter(_mem_cache)), None)
    _mem_cache[key] = doc


async def _is_cache_enabled() -> bool:
    try:
        from AnnieXMedia.utils.database import is_autocache

        return await is_autocache()
    except Exception:
        return True


async def get_cached_track(vidid: str, is_video: bool = False) -> Optional[Dict[str, Any]]:
    """Look up Telegram file_id + duration metadata in memory, then MongoDB."""
    if not await _is_cache_enabled():
        return None
    vid = str(vidid or "").strip()
    if not is_valid_vidid(vid):
        return None
    mode = "video" if is_video else "audio"
    key = _cache_key(vid, is_video)
    if cached := _mem_cache.get(key):
        return cached
    try:
        doc = await track_cachedb.find_one({"vidid": vid, "mode": mode})
    except Exception as exc:
        log.debug(f"track_cache lookup error for {vid}: {exc}")
        return None
    if doc and doc.get("file_id"):
        entry = {
            "vidid": vid,
            "mode": mode,
            "file_id": str(doc["file_id"]),
            "duration": str(doc.get("duration") or "0:00"),
            "seconds": int(doc.get("seconds") or 0),
            "title": str(doc.get("title") or vid),
            "ext": sanitize_ext(doc.get("ext") or ("mp4" if is_video else "webm")),
        }
        _remember(key, entry)
        return entry
    return None


async def _invalidate_cached_track(vidid: str, is_video: bool) -> None:
    key = _cache_key(vidid, is_video)
    _mem_cache.pop(key, None)
    mode = "video" if is_video else "audio"
    with contextlib.suppress(Exception):
        await track_cachedb.delete_one({"vidid": vidid, "mode": mode})


def find_local_media(vidid: str, is_video: bool = False) -> Optional[str]:
    if not is_valid_vidid(vidid):
        return None
    if is_video:
        exts = ("mp4", "mkv", "webm")
        names = [f"{vidid}.v.{ext}" for ext in exts]
    else:
        exts = ("mp3", "m4a", "webm", "ogg", "opus", "mp4", "mkv")
        names = [f"{vidid}.{ext}" for ext in exts]
    for fname in names:
        p = safe_path_under(DOWNLOAD_DIR, fname)
        if p is None:
            continue
        path = str(p)
        try:
            if os.path.isfile(path) and os.path.getsize(path) >= 2048:
                return path
        except OSError:
            continue
    return None


async def download_from_tg_cache(vidid: str, is_video: bool = False, title: str = "") -> Optional[str]:
    """Fetch cached track directly from Telegram CDN by file_id, bypassing yt-dlp & ffmpeg."""
    vid = str(vidid or "").strip()
    if not is_valid_vidid(vid):
        return None

    if local := find_local_media(vid, is_video=is_video):
        stats["disk_hits"] += 1
        return local

    doc = await get_cached_track(vid, is_video=is_video)
    if not doc:
        stats["misses"] += 1
        return None

    from AnnieXMedia import app

    if not getattr(app, "id", 0) or not getattr(app, "is_connected", False):
        stats["misses"] += 1
        return None

    allowed_exts = ("mp4", "mkv", "webm") if is_video else ("mp3", "m4a", "webm", "ogg", "opus", "mp4", "mkv")
    default_ext = "mp4" if is_video else "webm"
    ext = sanitize_ext(doc.get("ext") or default_ext, allowed=allowed_exts, default=default_ext)
    suffix = ".v" if is_video else ""
    safe_target = safe_path_under(DOWNLOAD_DIR, f"{vid}{suffix}.{ext}")
    if safe_target is None:
        stats["misses"] += 1
        return None
    final_path = str(safe_target)
    part_path = f"{final_path}.tgpart"

    key = _cache_key(vid, is_video)
    existing_fut: Optional[asyncio.Future] = None
    fut: Optional[asyncio.Future] = None
    async with _inflight_lock:
        if key in _tg_inflight:
            existing_fut = _tg_inflight[key]
        else:
            fut = asyncio.get_running_loop().create_future()
            _tg_inflight[key] = fut

    if existing_fut is not None:
        try:
            return await asyncio.shield(existing_fut)
        except asyncio.CancelledError:
            raise
        except Exception:
            return None

    result_path: Optional[str] = None
    try:
        await asyncio.to_thread(os.makedirs, DOWNLOAD_DIR, exist_ok=True)
        dl = await asyncio.wait_for(
            app.download_media(doc["file_id"], file_name=part_path),
            timeout=35.0,
        )
        if dl and os.path.isfile(dl) and os.path.getsize(dl) >= 2048:
            await asyncio.to_thread(os.replace, dl, final_path)
            result_path = final_path
            stats["tg_hits"] += 1
            log.info(f"⚡ Telegram Cache Hit [{doc.get('title') or title or vid}] ({vid})")
        else:
            with contextlib.suppress(OSError):
                if dl and os.path.isfile(dl):
                    await asyncio.to_thread(os.remove, dl)
    except BadRequest as exc:
        log.warning(f"Invalid cached file_id for {vid}, purging stale cache: {exc}")
        _record_cache_error(f"Stale file_id {vid}", exc, "download_errors")
        await _invalidate_cached_track(vid, is_video)
    except Exception as exc:
        _record_cache_error(f"TG cache download failed ({vid})", exc, "download_errors")
    finally:
        with contextlib.suppress(OSError):
            if os.path.isfile(part_path):
                await asyncio.to_thread(os.remove, part_path)
        if fut is not None and not fut.done():
            fut.set_result(result_path)
        async with _inflight_lock:
            _tg_inflight.pop(key, None)

    if not result_path:
        stats["misses"] += 1
    return result_path


async def _resolve_duration(file_path: str, duration_min: str, duration_sec: int) -> tuple[str, int]:
    sec = int(duration_sec or 0)
    dmin = str(duration_min or "").strip()
    if sec <= 0 and dmin and ":" in dmin:
        with contextlib.suppress(Exception):
            sec = max(int(time_to_seconds(dmin)), 0)
    if sec <= 0 and os.path.isfile(file_path):
        with contextlib.suppress(Exception):
            raw = await asyncio.to_thread(check_duration, file_path)
            sec = max(int(float(raw or 0)), 0)
    if (not dmin or dmin == "None") and sec > 0:
        dmin = seconds_to_min(sec)
    return (dmin or "0:00", sec)


async def _upload_worker(
    vid: str,
    file_path: str,
    title: str,
    duration_min: str,
    duration_sec: int,
    is_video: bool,
) -> bool:
    key = _cache_key(vid, is_video)
    mode = "video" if is_video else "audio"
    try:
        if not await _is_cache_enabled():
            return False
        from AnnieXMedia import app

        if not getattr(app, "id", 0) or not getattr(app, "is_connected", False):
            return False
        if not config.LOGGER_ID:
            _record_cache_error("TG cache upload disabled", "LOGGER_ID is not set", "upload_errors")
            return False
        if await get_cached_track(vid, is_video=is_video):
            return False
        if not os.path.isfile(file_path):
            return False
        size = os.path.getsize(file_path)
        if size <= 2048 or size > _MAX_TG_CACHE_BYTES:
            return False

        dmin, sec = await _resolve_duration(file_path, duration_min, duration_sec)
        clean_title = (str(title or vid).strip() or vid)[:100]
        ext = sanitize_ext(os.path.splitext(file_path)[1].lstrip(".") or ("mp4" if is_video else "webm"))
        if ext == "bin":
            ext = "mp4" if is_video else "webm"
        caption = f"💾 Cache [{mode.upper()}] | {clean_title}\nID: {vid} • {dmin}"

        async def _send():
            if is_video:
                return await app.send_video(
                    config.LOGGER_ID,
                    video=file_path,
                    caption=caption,
                    duration=sec or 0,
                    supports_streaming=True,
                    disable_notification=True,
                )
            return await app.send_audio(
                config.LOGGER_ID,
                audio=file_path,
                caption=caption,
                title=clean_title,
                duration=sec or 0,
                disable_notification=True,
            )

        try:
            sent = await asyncio.wait_for(_send(), timeout=180.0)
        except FloodWait as e:
            wait_s = int(getattr(e, "value", 0) or 0)
            if wait_s > 30:
                return False
            await asyncio.sleep(max(1, wait_s))
            sent = await asyncio.wait_for(_send(), timeout=180.0)

        media = getattr(sent, "video", None) if is_video else (getattr(sent, "audio", None) or getattr(sent, "document", None))
        file_id = getattr(media, "file_id", None) if media else None
        if not file_id:
            return False

        doc = {
            "vidid": vid,
            "mode": mode,
            "file_id": str(file_id),
            "duration": dmin,
            "seconds": sec,
            "title": clean_title,
            "ext": ext,
            "updated_at": int(time.time()),
        }
        await track_cachedb.update_one(
            {"vidid": vid, "mode": mode},
            {"$set": doc},
            upsert=True,
        )
        _remember(key, doc)
        stats["uploads"] += 1
        log.info(f"💾 Cached track to Telegram/MongoDB: {clean_title} ({vid}, {dmin})")
        return True
    except Exception as exc:
        _record_cache_error(f"Track cache upload failed ({vid})", exc, "upload_errors")
        return False
    finally:
        _uploading_keys.discard(key)
        unpin_path(file_path)


def _parse_download_candidate(fname: str) -> Optional[tuple[str, bool]]:
    if ".part" in fname or fname.endswith((".tgpart", ".ytdl", ".temp")):
        return None
    stem, ext = os.path.splitext(fname)
    if not ext:
        return None
    if stem.endswith(".v"):
        vid = stem[:-2]
        is_video = True
    else:
        vid = stem
        is_video = False
    return (vid, is_video) if is_valid_vidid(vid) else None


def _scan_download_candidates() -> list[tuple[str, str, bool]]:
    out: list[tuple[str, str, bool]] = []
    if not os.path.isdir(DOWNLOAD_DIR):
        return out
    try:
        with os.scandir(DOWNLOAD_DIR) as entries:
            for entry in entries:
                if not entry.is_file(follow_symlinks=False):
                    continue
                parsed = _parse_download_candidate(entry.name)
                if not parsed:
                    continue
                try:
                    sz = entry.stat().st_size
                except OSError:
                    continue
                if sz <= 2048 or sz > _MAX_TG_CACHE_BYTES:
                    continue
                out.append((entry.path, parsed[0], parsed[1]))
    except OSError:
        pass
    return out


async def offload_downloads_to_tg_and_mongo(
    max_files: int = 12,
    deadline_sec: float = 45.0,
) -> Dict[str, int]:
    """Upload uncached local tracks to Telegram Group + MongoDB before purging disk storage."""
    summary = {"scanned": 0, "uploaded": 0, "already_cached": 0, "skipped": 0, "errors": 0}
    candidates = await asyncio.to_thread(_scan_download_candidates)
    summary["scanned"] = len(candidates)
    if not candidates or not config.LOGGER_ID:
        return summary

    # Batch check MongoDB cache status in a single $in query
    batch_vids = list({vid for _fp, vid, _v in candidates})
    existing_keys: set[str] = set()
    for fpath, vid, is_video in candidates:
        k = _cache_key(vid, is_video)
        if k in _mem_cache:
            existing_keys.add(k)
    missing_vids = [v for v in batch_vids if _cache_key(v, False) not in existing_keys or _cache_key(v, True) not in existing_keys]
    if missing_vids:
        with contextlib.suppress(Exception):
            cur = track_cachedb.find({"vidid": {"$in": missing_vids}}, projection={"vidid": 1, "mode": 1})
            async for doc in cur:
                v = str(doc.get("vidid") or "")
                is_v = str(doc.get("mode") or "") == "video"
                if v:
                    existing_keys.add(_cache_key(v, is_v))

    deadline = time.monotonic() + max(5.0, float(deadline_sec))
    attempted = 0
    for fpath, vid, is_video in candidates:
        if time.monotonic() >= deadline or attempted >= max_files:
            break
        key = _cache_key(vid, is_video)
        if key in _uploading_keys:
            summary["skipped"] += 1
            continue
        if key in existing_keys or await get_cached_track(vid, is_video=is_video):
            summary["already_cached"] += 1
            continue
        _uploading_keys.add(key)
        pin_path(fpath)
        attempted += 1
        ok = await _upload_worker(vid, fpath, vid, "", 0, is_video)
        if ok:
            summary["uploaded"] += 1
        else:
            summary["errors"] += 1
    return summary


async def resolve_missing_local_file(entry: Optional[Dict[str, Any]], queued: str) -> str:
    """Re-hydrate missing local file from Telegram Group + MongoDB cache or YouTube if cleaned."""
    if not queued or str(queued).startswith(("http://", "https://")) or os.path.exists(queued):
        return queued
    if not isinstance(entry, dict):
        return queued
    vid = str(entry.get("vidid") or "").strip()
    if not is_valid_vidid(vid):
        return queued
    is_vid = str(entry.get("streamtype") or "audio") == "video"
    title = str(entry.get("title") or vid)
    path = await download_from_tg_cache(vid, is_video=is_vid, title=title)
    if not path:
        try:
            from AnnieXMedia import YouTube

            path, direct = await YouTube.download(vid, None, videoid=True, video=is_vid, title=title)
            if not direct:
                path = None
        except Exception:
            path = None
    if path:
        old_file = entry.get("file")
        if old_file and old_file != path and old_file in config.autoclean:
            with contextlib.suppress(ValueError):
                config.autoclean.remove(old_file)
        entry["file"] = path
        if not str(path).startswith(("http://", "https://")) and path not in config.autoclean:
            config.autoclean.append(path)
        return path
    return queued


def schedule_cache_upload(
    vidid: str,
    file_path: str,
    title: str = "",
    duration_min: str = "",
    duration_sec: int = 0,
    is_video: bool = False,
) -> None:
    """Queue a non-blocking background upload to cache file_id in Telegram + MongoDB."""
    vid = str(vidid or "").strip()
    if not is_valid_vidid(vid) or not file_path or not os.path.isfile(file_path):
        return
    key = _cache_key(vid, is_video)
    if key in _uploading_keys or key in _mem_cache:
        return
    try:
        size = os.path.getsize(file_path)
        if size <= 2048 or size > _MAX_TG_CACHE_BYTES:
            return
    except OSError:
        return

    _uploading_keys.add(key)
    pin_path(file_path)
    try:
        loop = asyncio.get_running_loop()
        task = loop.create_task(_upload_worker(vid, file_path, title, duration_min, duration_sec, is_video))
        _bg_tasks.add(task)
        task.add_done_callback(_bg_tasks.discard)
    except RuntimeError:
        _uploading_keys.discard(key)
        unpin_path(file_path)


async def cancel_bg_tasks(timeout: float = 3.0) -> None:
    """Cancel any pending Telegram upload tasks cleanly during shutdown."""
    pending = [t for t in list(_bg_tasks) if not t.done()]
    for t in pending:
        t.cancel()
    if pending:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(asyncio.gather(*pending, return_exceptions=True), timeout=timeout)
    _bg_tasks.clear()


async def prune_stale_mongo_cache(max_age_days: int = 30, batch_limit: int = 500) -> int:
    """Delete oldest untouched track_cache metadata rows when MongoDB quota runs high."""
    cutoff = int(time.time()) - (max(1, int(max_age_days)) * 86400)
    stale_ids: list = []
    try:
        cursor = track_cachedb.find(
            {"updated_at": {"$lt": cutoff}},
            projection={"_id": 1, "vidid": 1, "mode": 1},
            sort=[("updated_at", 1)],
        ).limit(max(1, int(batch_limit)))
        async for doc in cursor:
            stale_ids.append(doc["_id"])
            vid = str(doc.get("vidid") or "")
            is_v = str(doc.get("mode") or "") == "video"
            if vid:
                _mem_cache.pop(_cache_key(vid, is_v), None)
        if stale_ids:
            res = await track_cachedb.delete_many({"_id": {"$in": stale_ids}})
            deleted = int(getattr(res, "deleted_count", len(stale_ids)) or 0)
            log.info(f"🧹 Pruned {deleted} stale track_cache metadata entries (older than {max_age_days}d).")
            return deleted
    except Exception as exc:
        log.debug(f"Mongo track_cache prune skipped: {redact_secrets(str(exc))[:120]}")
    return 0
