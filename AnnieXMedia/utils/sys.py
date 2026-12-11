# Authored By Certified Coders © 2025
import asyncio
import contextlib
import time

from AnnieXMedia.misc import _boot_
from AnnieXMedia.utils.formatters import get_readable_time


def _sync_sys_stats():
    import psutil
    from AnnieXMedia.core.self_heal import _read_container_metrics

    bot_uptime = int(time.time() - _boot_)
    UP = f"{get_readable_time(bot_uptime)}"
    cm = _read_container_metrics()
    CPU = f"{float(psutil.cpu_percent(interval=None)):.1f}%"
    RAM = f"{float(cm['ram_pct']):.1f}% ({float(cm['used_mb']):.0f}/{float(cm['total_mb']):.0f}ᴍʙ)"
    DISK = (
        f"{float(cm['disk_pct']):.1f}% "
        f"({float(cm['disk_used_mb']) / 1024:.2f}/{float(cm['disk_total_mb']) / 1024:.1f}ɢʙ)"
    )
    return UP, CPU, RAM, DISK


async def bot_sys_stats():
    return await asyncio.to_thread(_sync_sys_stats)


async def graceful_shutdown_for_exec() -> None:
    """Release web server, Telegram clients, active calls, HTTP pools, and lease before os.execv."""
    from AnnieXMedia import Carbon, app, userbot
    from AnnieXMedia.core.call import StreamController
    from AnnieXMedia.core.self_heal import (
        has_yielded_session,
        release_instance_lease,
        stop_self_heal,
    )
    from AnnieXMedia.core.server import stop_web_server
    from AnnieXMedia.utils.downloader import close_http_session

    with contextlib.suppress(Exception):
        from AnnieXMedia.core.track_cache import offload_downloads_to_tg_and_mongo

        await asyncio.wait_for(offload_downloads_to_tg_and_mongo(max_files=3, deadline_sec=3.5), timeout=4.5)

    for step in (
        stop_self_heal,
        StreamController.stop,
        userbot.stop,
        app.stop,
        Carbon.close,
        close_http_session,
        stop_web_server,
    ):
        try:
            await asyncio.wait_for(step(), timeout=5.0)
        except Exception:
            pass
    if not has_yielded_session():
        await asyncio.sleep(2.0)
    try:
        await asyncio.wait_for(release_instance_lease(), timeout=3.0)
    except Exception:
        pass
