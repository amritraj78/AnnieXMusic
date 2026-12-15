# Authored By Certified Coders © 2025
import asyncio
import contextlib
import importlib
import sys

from pyrogram import idle
from pytgcalls.exceptions import NoActiveGroupCall

import config
from AnnieXMedia import Carbon, LOGGER, app, userbot
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.core.dir import prune_storage_cache, purge_stale_playback_dir, snapshot_protected_paths
from AnnieXMedia.core.mongo import ensure_indexes
from AnnieXMedia.core.security import close_security_httpx
from AnnieXMedia.core.self_heal import (
    _release_memory_async,
    acquire_instance_lease,
    has_yielded_session,
    release_instance_lease,
    start_lease_heartbeat,
    start_self_heal,
    stop_self_heal,
)
from AnnieXMedia.core.server import start_web_server, stop_web_server
from AnnieXMedia.core.tasks import cancel_all_tasks, spawn_task
from AnnieXMedia.core.vc_state import restore_vc_sessions
from AnnieXMedia.misc import sudo
from AnnieXMedia.plugins import ALL_MODULES
from AnnieXMedia.utils.database import get_banned_users, get_gbanned
from AnnieXMedia.utils.cookie_handler import fetch_and_store_cookies
from AnnieXMedia.utils.downloader import close_http_session
from config import BANNED_USERS


async def _periodic_storage_cleanup(interval_seconds: int = 1800):
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            protected = snapshot_protected_paths()
            await asyncio.to_thread(prune_storage_cache, 10800, 450 * 1024 * 1024, protected)
        except Exception:
            pass


async def init():
    # Start healthcheck & Mini App web server for Koyeb / Render / PaaS deployment
    await start_web_server()

    if not config.BOT_TOKEN or not str(config.BOT_TOKEN).strip():
        LOGGER(__name__).error("BOT_TOKEN is missing! Set BOT_TOKEN in environment variables.")
        await stop_web_server()
        sys.exit(1)

    await asyncio.gather(
        ensure_indexes(),
        asyncio.to_thread(purge_stale_playback_dir),
        asyncio.to_thread(prune_storage_cache, 3600),
    )

    if (
        not config.STRING1
        and not config.STRING2
        and not config.STRING3
        and not config.STRING4
        and not config.STRING5
    ):
        LOGGER(__name__).error("ᴀssɪsᴛᴀɴᴛ sᴇssɪᴏɴ ɴᴏᴛ ғɪʟʟᴇᴅ, ᴘʟᴇᴀsᴇ ғɪʟʟ ᴀ ᴘʏʀᴏɢʀᴀᴍ sᴇssɪᴏɴ...")
        await stop_web_server()
        sys.exit(1)

    async def _load_cookies_boot():
        try:
            src = await fetch_and_store_cookies()
            if src == "unset":
                LOGGER("AnnieXMedia").info(
                    "ℹ️ YouTube COOKIE_URL not set — running cookie-less fallback waterfall (/setcookies supported)."
                )
            else:
                LOGGER("AnnieXMedia").info(f"ʏᴏᴜᴛᴜʙᴇ ᴄᴏᴏᴋɪᴇs ʟᴏᴀᴅᴇᴅ ({src}) ✅")
        except Exception as e:
            LOGGER("AnnieXMedia").warning(f"⚠️ᴄᴏᴏᴋɪᴇ ᴇʀʀᴏʀ: {e}")

    async def _load_bans_boot():
        try:
            g_users, b_users = await asyncio.gather(get_gbanned(), get_banned_users())
            for user_id in (*g_users, *b_users):
                BANNED_USERS.add(user_id)
        except Exception as e:
            LOGGER("AnnieXMedia").warning(f"Failed to preload banned users: {e}")

    await asyncio.gather(_load_cookies_boot(), sudo(), _load_bans_boot())

    cleanup_task = None
    try:
        await acquire_instance_lease()
        start_lease_heartbeat()
        await app.start()
        if has_yielded_session():
            return
        for all_module in ALL_MODULES:
            importlib.import_module("AnnieXMedia.plugins" + all_module)

        LOGGER("AnnieXMedia.plugins").info("ᴀɴɴɪᴇ's ᴍᴏᴅᴜʟᴇs ʟᴏᴀᴅᴇᴅ...")

        await StreamController.start()
        if has_yielded_session():
            return
        await userbot.start()
        if has_yielded_session():
            return

        async def _boot_logger_warmup():
            try:
                await StreamController.stream_call("http://docs.evostream.com/sample_content/assets/sintel1m720p.mp4")
            except NoActiveGroupCall:
                LOGGER("AnnieXMedia").warning(
                    "Voice chat in LOGGER_ID is not active. Group calls will be joined on-demand."
                )
            except Exception as e:
                detail = f"{type(e).__name__}: {e}".strip(": ") if str(e).strip() else type(e).__name__
                LOGGER("AnnieXMedia").warning(f"Initial logger call test skipped: {detail}")

        await StreamController.decorators()
        start_self_heal()
        spawn_task(_boot_logger_warmup(), name="logger_call_warmup")
        from AnnieXMedia.core.git import git

        spawn_task(asyncio.to_thread(git), name="git_upstream_sync")
        spawn_task(restore_vc_sessions(), name="vc_auto_resume")
        from AnnieXMedia.plugins.Manager.promote import restore_pending_tempadmins

        spawn_task(restore_pending_tempadmins(), name="restore_tempadmins")
        cleanup_task = asyncio.create_task(_periodic_storage_cleanup())
        with contextlib.suppress(Exception):
            await _release_memory_async()
        LOGGER("AnnieXMedia").info(
            "\x41\x6e\x6e\x69\x65\x20\x4d\x75\x73\x69\x63\x20\x52\x6f\x62\x6f\x74\x20\x53\x74\x61\x72\x74\x65\x64\x20\x53\x75\x63\x63\x65\x73\x73\x66\x75\x6c\x6c\x79\x2e\x2e\x2e"
        )
        await idle()
    finally:
        if cleanup_task is not None:
            cleanup_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cleanup_task
        with contextlib.suppress(Exception):
            await asyncio.wait_for(stop_self_heal(), timeout=5.0)
        with contextlib.suppress(Exception):
            await cancel_all_tasks(timeout=4.0)
        for step in (
            StreamController.stop,
            userbot.stop,
            app.stop,
            Carbon.close,
            close_http_session,
            close_security_httpx,
            stop_web_server,
        ):
            with contextlib.suppress(Exception):
                await asyncio.wait_for(step(), timeout=6.0)
        if not has_yielded_session():
            await asyncio.sleep(2.0)
        await release_instance_lease()
        LOGGER("AnnieXMedia").info("sᴛᴏᴘᴘɪɴɢ ᴀɴɴɪᴇ ᴍᴜsɪᴄ ʙᴏᴛ ...")


if __name__ == "__main__":
    asyncio.run(init())
