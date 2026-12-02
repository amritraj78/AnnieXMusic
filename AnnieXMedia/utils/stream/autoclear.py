# Authored By Certified Coders © 2025
import asyncio
import os

from config import autoclean


def _remove_if_file(path: str) -> None:
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


async def _clean_entry(entry: dict):
    if not isinstance(entry, dict):
        return
    for key in ("file", "speed_path"):
        rem = entry.get(key)
        if not rem:
            continue
        if rem in autoclean:
            autoclean.remove(rem)
        try:
            from AnnieXMedia.core.track_cache import is_path_pinned

            if is_path_pinned(rem):
                continue
        except Exception:
            pass
        if autoclean.count(rem) == 0:
            rem_s = str(rem)
            if not rem_s.startswith(("http://", "https://")) and not os.path.basename(rem_s).startswith(("vid_", "live_", "index_")):
                await asyncio.to_thread(_remove_if_file, rem_s)


async def auto_clean(popped):
    if not popped:
        return
    try:
        if isinstance(popped, list):
            for entry in popped:
                await _clean_entry(entry)
        elif isinstance(popped, dict):
            await _clean_entry(popped)
    except Exception:
        pass
