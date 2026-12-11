# Authored By Certified Coders © 2025
import contextlib
import os
import shutil
import time
from typing import Any, Dict, Optional

from ..logging import LOGGER

BASE_DIR = os.getcwd()
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
COUPLE_DIR = os.path.join(BASE_DIR, "couples")
CACHE_DIR = os.path.join(BASE_DIR, "cache")
BACKUP_DIR = os.path.join(BASE_DIR, "AnnieXMediaBackup")
PLAYBACK_DIR = os.path.join(BASE_DIR, "playback")
RAW_DIR = os.path.join(BASE_DIR, "raw_files")

_LOG_FILES = ("ignored_errors.log", "AnnieXMusic.log", "log.txt")
_TEMP_EXTS = (".tgpart", ".ytdl", ".temp")


def _collect_queued_paths() -> set[str]:
    """Return normalized file paths currently referenced by active or queued tracks."""
    protected: set[str] = set()
    try:
        from AnnieXMedia.misc import db

        for _, q in list(db.items()):
            if not isinstance(q, list):
                continue
            for entry in list(q):
                if not isinstance(entry, dict):
                    continue
                for key in ("file", "speed_path", "prefetched_file"):
                    val = entry.get(key)
                    if isinstance(val, str) and not val.startswith(("vid_", "live_", "index_", "http://", "https://")):
                        protected.add(os.path.realpath(val))
    except Exception:
        pass
    return protected


def snapshot_protected_paths() -> set[str]:
    """Capture an immutable set of active/queued and pinned paths on the event loop thread."""
    protected = _collect_queued_paths()
    try:
        from AnnieXMedia.core.track_cache import snapshot_pinned_paths

        protected.update(snapshot_pinned_paths())
    except Exception:
        pass
    return protected


def _is_temp_transfer_file(name: str) -> bool:
    return ".part" in name or name.endswith(_TEMP_EXTS)


def _prune_stale_subdirs(root: str, now: float, age_limit: int) -> int:
    removed = 0
    if not os.path.isdir(root):
        return 0
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                try:
                    if now - entry.stat().st_mtime > age_limit:
                        shutil.rmtree(entry.path, ignore_errors=True)
                        removed += 1
                except OSError:
                    continue
    except OSError:
        pass
    return removed


def purge_stale_playback_dir() -> int:
    """Remove leftover disk-reencoded speed files from playback/ on startup."""
    removed = 0
    if not os.path.isdir(PLAYBACK_DIR):
        return 0
    try:
        for root, _, fnames in os.walk(PLAYBACK_DIR):
            for fn in fnames:
                fp = os.path.join(root, fn)
                with contextlib.suppress(OSError):
                    os.remove(fp)
                    removed += 1
    except OSError:
        pass
    return removed


def prune_storage_cache(
    max_age_seconds: int = 10800,
    max_total_bytes: int = 450 * 1024 * 1024,
    protected_paths: Optional[set[str]] = None,
) -> int:
    """Remove old downloaded/cached media files and cap disk footprint on PaaS hosts."""
    now = time.time()
    removed = 0
    files = []
    if protected_paths is None:
        queued_paths = _collect_queued_paths()
        pinned_paths: set[str] = set()
        with contextlib.suppress(Exception):
            from AnnieXMedia.core.track_cache import snapshot_pinned_paths

            pinned_paths = snapshot_pinned_paths()
        protected = queued_paths | pinned_paths
    else:
        protected = protected_paths

    folders = [DOWNLOAD_DIR, CACHE_DIR, COUPLE_DIR, RAW_DIR]
    if os.path.isdir(PLAYBACK_DIR):
        try:
            with os.scandir(PLAYBACK_DIR) as subs:
                for sub in subs:
                    if sub.is_dir():
                        folders.append(sub.path)
        except OSError:
            pass

    stale_tmp_age = max(1800, max_age_seconds)
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        age_limit = 172800 if folder == COUPLE_DIR else max_age_seconds
        if folder in (CACHE_DIR, RAW_DIR):
            removed += _prune_stale_subdirs(folder, now, min(3600, max_age_seconds or 3600))
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    real = os.path.realpath(entry.path)
                    if real in protected:
                        continue
                    try:
                        st = entry.stat()
                    except OSError:
                        continue
                    is_tmp = _is_temp_transfer_file(entry.name)
                    if is_tmp:
                        # Clean only abandoned partial transfers old enough not to be active
                        if now - st.st_mtime > stale_tmp_age:
                            with contextlib.suppress(OSError):
                                os.remove(entry.path)
                                removed += 1
                        continue
                    if now - st.st_mtime > age_limit:
                        try:
                            os.remove(entry.path)
                            removed += 1
                        except OSError:
                            pass
                    else:
                        files.append((st.st_mtime, st.st_size, entry.path))
        except OSError:
            continue

    total_size = sum(item[1] for item in files)
    if total_size > max_total_bytes:
        # Never prune very recent files (< 5 min) even during busy bursts
        recent_cutoff = now - 300
        for mtime, size, path in sorted(files, key=lambda x: x[0]):
            if total_size <= max_total_bytes:
                break
            if mtime > recent_cutoff:
                continue
            try:
                os.remove(path)
                total_size -= size
                removed += 1
            except OSError:
                pass

    return removed


def purge_stale_playback_dir() -> int:
    """Remove leftover disk-reencoded speed files from playback/ on startup."""
    removed = 0
    if not os.path.isdir(PLAYBACK_DIR):
        return 0
    try:
        for root, _, fnames in os.walk(PLAYBACK_DIR):
            for fn in fnames:
                fp = os.path.join(root, fn)
                with contextlib.suppress(OSError):
                    os.remove(fp)
                    removed += 1
    except OSError:
        pass
    return removed


def _dir_size_and_count(path: str) -> tuple[int, int]:
    total_b = 0
    count = 0
    if not os.path.isdir(path):
        return 0, 0
    try:
        for root, _, fnames in os.walk(path):
            for fn in fnames:
                fp = os.path.join(root, fn)
                try:
                    total_b += os.path.getsize(fp)
                    count += 1
                except OSError:
                    continue
    except OSError:
        pass
    return total_b, count


def get_app_storage_breakdown() -> Dict[str, Any]:
    """Return byte and MB usage across ephemeral app storage directories and log files."""
    buckets: Dict[str, tuple[int, int]] = {}
    for label, path in (
        ("downloads", DOWNLOAD_DIR),
        ("cache", CACHE_DIR),
        ("raw_files", RAW_DIR),
        ("playback", PLAYBACK_DIR),
        ("couples", COUPLE_DIR),
        ("backup", BACKUP_DIR),
    ):
        buckets[label] = _dir_size_and_count(path)

    log_b = 0
    log_c = 0
    for lf in _LOG_FILES:
        if os.path.isfile(lf):
            try:
                log_b += os.path.getsize(lf)
                log_c += 1
            except OSError:
                pass
    buckets["logs"] = (log_b, log_c)

    total_bytes = sum(v[0] for v in buckets.values())
    total_files = sum(v[1] for v in buckets.values())
    return {
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "total_files": total_files,
        "folders_mb": {k: round(v[0] / (1024 * 1024), 2) for k, v in buckets.items()},
        "folders_files": {k: v[1] for k, v in buckets.items()},
    }


def clean_local_storage(
    protected_paths: Optional[set[str]] = None,
    *,
    include_downloads: bool = True,
    max_log_bytes: int = 262144,
    preserve_recent_sec: int = 45,
) -> Dict[str, Any]:
    """Safely purge ephemeral caches, downloads, playback leftovers, and oversized logs."""
    now = time.time()
    if protected_paths is None:
        protected = snapshot_protected_paths()
    else:
        protected = protected_paths

    removed_files = 0
    skipped_protected = 0
    freed_bytes = 0

    targets = [CACHE_DIR, RAW_DIR, PLAYBACK_DIR, BACKUP_DIR, COUPLE_DIR]
    if include_downloads:
        targets.insert(0, DOWNLOAD_DIR)

    for folder in targets:
        if not os.path.isdir(folder):
            continue
        is_dl_or_play = folder in (DOWNLOAD_DIR, PLAYBACK_DIR)
        for root, dirs, fnames in os.walk(folder, topdown=False):
            for fn in fnames:
                fp = os.path.join(root, fn)
                real = os.path.realpath(fp)
                if real in protected:
                    skipped_protected += 1
                    continue
                try:
                    st = os.stat(fp)
                except OSError:
                    continue
                # Preserve very fresh downloads/transfers unless disk is nearly full (>45s safe margin)
                if is_dl_or_play and preserve_recent_sec > 0 and (now - st.st_mtime) < preserve_recent_sec:
                    skipped_protected += 1
                    continue
                if folder == COUPLE_DIR and (now - st.st_mtime) < 3600:
                    continue
                try:
                    os.remove(fp)
                    removed_files += 1
                    freed_bytes += st.st_size
                except OSError:
                    pass
            for dn in dirs:
                dp = os.path.join(root, dn)
                with contextlib.suppress(OSError):
                    if not os.listdir(dp):
                        os.rmdir(dp)

    for lf in _LOG_FILES:
        if os.path.isfile(lf):
            try:
                sz = os.path.getsize(lf)
                if sz > max_log_bytes:
                    with open(lf, "w", encoding="utf-8"):
                        pass
                    freed_bytes += sz
            except OSError:
                pass

    return {
        "removed_files": removed_files,
        "skipped_protected": skipped_protected,
        "freed_bytes": freed_bytes,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
    }


def StorageManager():

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(COUPLE_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    os.makedirs(RAW_DIR, exist_ok=True)

    LOGGER(__name__).info("Directories Updated.")
