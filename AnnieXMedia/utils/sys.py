# Authored By Certified Coders © 2025
import asyncio
import time

from AnnieXMedia.misc import _boot_
from AnnieXMedia.utils.formatters import get_readable_time


def _sync_sys_stats():
    import psutil

    bot_uptime = int(time.time() - _boot_)
    UP = f"{get_readable_time(bot_uptime)}"
    CPU = f"{psutil.cpu_percent(interval=None)}%"
    RAM = f"{psutil.virtual_memory().percent}%"
    DISK = f"{psutil.disk_usage('/').percent}%"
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
