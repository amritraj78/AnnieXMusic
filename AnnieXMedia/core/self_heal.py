# Authored By Certified Coders © 2025
"""Self-healing watchdog, idle optimization, error auto-recovery, and keep-alive persistence engine."""
import asyncio
import contextlib
import ctypes
import gc
import html
import os
import signal
import sys
import time
import uuid
import weakref
from typing import Any, Dict, Optional

import aiohttp
from pymongo.errors import PyMongoError
from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config
from AnnieXMedia.core.dir import (
    clean_local_storage,
    get_app_storage_breakdown,
    prune_storage_cache,
    snapshot_protected_paths,
)
from AnnieXMedia.core.http_pool import close_http_session, get_http_session
from AnnieXMedia.core.mongo import _mongo_async_, ensure_indexes
from AnnieXMedia.core.security import is_safe_http_url, redact_secrets
from AnnieXMedia.logging import LOGGER

log = LOGGER(__name__)

_START_TS = time.time()
_MAX_BOT_DOWN_STREAK = 6
_STALL_OVERTIME_SEC = 45.0
_GHOST_CONFIRM_TICKS = 2
_ALERT_COOLDOWN_SEC = 300.0
_STORAGE_ALERT_COOLDOWN_SEC = 900.0
_AUTO_90_COOLDOWN_SEC = 300.0
_COOKIE_REFRESH_SEC = 21600.0
_COOKIE_ERR_COOLDOWN = 900.0
_IDLE_MAINT_SEC = 300.0
_IDLE_GC_SEC = 600.0
_PRESSURE_CLEAN_SEC = 180.0
_RAM_PRESSURE_PCT = 84.0
_MIN_FREE_RAM_MB = 64.0
_DISK_PRESSURE_PCT = 82.0
_STORAGE_WARN_PCT = float(getattr(config, "STORAGE_WARN_PCT", 75.0) or 75.0)
_DISK_CRITICAL_PCT = float(getattr(config, "STORAGE_CRITICAL_PCT", 90.0) or 90.0)
_MEDIA_WARN_MB = float(getattr(config, "STORAGE_WARN_MB", 350.0) or 350.0)
_MEDIA_CRITICAL_MB = float(getattr(config, "STORAGE_CRITICAL_MB", 420.0) or 420.0)
_MAX_CACHE_KEYS = 4096
_ERROR_HEAL_COOLDOWN_SEC = 15.0
_RECONNECT_COOLDOWN_SEC = 20.0
_MAX_DEBUG_LOG_BYTES = 5 * 1024 * 1024

_bot_down_streak = 0
_last_alert_ts = 0.0
_last_storage_alert_ts = 0.0
_last_auto_90_ts = 0.0
_last_cookie_refresh_ts = _START_TS
_last_cookie_err_refresh_ts = 0.0
_last_prune_ts = _START_TS
_last_idle_maint_ts = _START_TS
_last_gc_ts = _START_TS
_last_pressure_prune_ts = 0.0
_last_mongo_prune_ts = 0.0
_last_autoupdate_ts = _START_TS
_last_reconnect_heal_ts = 0.0
_download_failures = 0

_ghost_ticks: Dict[int, int] = {}
_leaked_call_ticks: Dict[int, int] = {}
_orphan_queue_ticks: Dict[int, int] = {}
_overtime_since: Dict[int, tuple[int, float]] = {}
_error_heal_cooldowns: Dict[str, float] = {}
_revoked_assistants: set[int] = set()
_reported_excs: "weakref.WeakSet[BaseException]" = weakref.WeakSet()
_heal_cycle_lock: Optional[asyncio.Lock] = None
_client_heal_lock: Optional[asyncio.Lock] = None
_storage_clean_lock: Optional[asyncio.Lock] = None
_yield_exit_handle: Optional[asyncio.TimerHandle] = None

_INSTANCE_ID = uuid.uuid4().hex
_LEASE_DOC_ID = "telegram_session_lease"
_LEASE_TTL_SEC = 18.0
_LEASE_HEARTBEAT_SEC = 4.0
_LEASE_WAIT_SEC = 90.0
_yielded_session = False
_yield_lock: Optional[asyncio.Lock] = None
_PERMANENT_AUTH_ERRORS = (
    "AuthKeyDuplicated",
    "AuthKeyUnregistered",
    "SessionRevoked",
    "UserDeactivated",
    "UserDeactivatedBan",
)
_PERMANENT_AUTH_TOKENS = (
    "AUTH_KEY_DUPLICATED",
    "SESSION_REVOKED",
    "AUTH_KEY_UNREGISTERED",
    "USER_DEACTIVATED",
)


def is_permanent_auth_error(exc: BaseException | str) -> bool:
    """Return True when Telegram has permanently invalidated an assistant session."""
    err_name = type(exc).__name__ if isinstance(exc, BaseException) else ""
    err_txt = str(exc or "").upper()
    return err_name in _PERMANENT_AUTH_ERRORS or any(tok in err_txt for tok in _PERMANENT_AUTH_TOKENS)


async def mark_assistant_revoked(
    idx: Optional[int],
    exc: BaseException | str,
    source: str = "assistant",
) -> str:
    """Record a permanently invalidated assistant slot and notify LOGGER_ID/OWNER_ID once."""
    from AnnieXMedia import app

    err_name = type(exc).__name__ if isinstance(exc, BaseException) else "AuthError"
    err_txt = redact_secrets(f"{err_name}: {exc}")[:200]
    health_state["last_error"] = err_txt
    health_state["last_error_source"] = f"{source}_{idx}" if idx else str(source)[:40]

    already_marked = bool(idx is not None and idx in _revoked_assistants)
    if idx is not None:
        _revoked_assistants.add(idx)
    with contextlib.suppress(Exception):
        from AnnieXMedia import userbot as _ub
        from AnnieXMedia.core import userbot as _ub_mod

        if idx is not None and idx in _ub_mod.assistants:
            _ub_mod.assistants.remove(idx)
        ub_slots = (_ub.one, _ub.two, _ub.three, _ub.four, _ub.five)
        health_state["assistants_online"] = sum(
            1
            for s_idx, ub in enumerate(ub_slots, 1)
            if ub is not None and s_idx not in _revoked_assistants and getattr(ub, "is_connected", False)
        )

    slot_label = f"ᴀssɪsᴛᴀɴᴛ {idx}" if idx else "ᴀssɪsᴛᴀɴᴛ"
    safe_err_html = html.escape(err_txt)
    log.error(f"🚨 {slot_label} session invalidated permanently ({err_txt}). Halting retries.")
    if not already_marked:
        alert = (
            f"🚨 <b>{slot_label} sᴇssɪᴏɴ ᴇxᴘɪʀᴇᴅ / ʀᴇᴠᴏᴋᴇᴅ</b>\n\n"
            f"<code>{safe_err_html}</code>\n\n"
            "ᴘʟᴇᴀsᴇ ɢᴇɴᴇʀᴀᴛᴇ ᴀ ғʀᴇsʜ <code>STRING_SESSION</code> ᴀɴᴅ ᴜᴘᴅᴀᴛᴇ ʏᴏᴜʀ ᴇɴᴠɪʀᴏɴᴍᴇɴᴛ ᴠᴀʀɪᴀʙʟᴇs."
        )
        sent_to = set()
        for target in (config.LOGGER_ID, config.OWNER_ID):
            if target and target not in sent_to and getattr(app, "id", 0) and getattr(app, "is_connected", False):
                sent_to.add(target)
                with contextlib.suppress(Exception):
                    await app.send_message(target, alert, parse_mode=ParseMode.HTML)
    return err_txt

_watchdog_task: Optional[asyncio.Task] = None
_keepalive_task: Optional[asyncio.Task] = None
_lease_task: Optional[asyncio.Task] = None
_running = False

health_state: Dict[str, Any] = {
    "db_ok": True,
    "bot_connected": True,
    "assistants_online": 0,
    "recoveries": 0,
    "auto_healed_errors": 0,
    "ghost_calls_healed": 0,
    "stalled_calls_healed": 0,
    "cookie_refreshes": 0,
    "idle_cleanups": 0,
    "pressure_cleanups": 0,
    "auto_updates": 0,
    "last_ram_pct": 0.0,
    "last_free_mb": 0.0,
    "last_rss_mb": 0.0,
    "last_disk_pct": 0.0,
    "last_disk_free_mb": 0.0,
    "last_disk_total_mb": 0.0,
    "last_app_storage_mb": 0.0,
    "storage_cleanups": 0,
    "storage_backups": 0,
    "last_storage_cleanup_at": 0,
    "last_idle_cleanup_at": 0,
    "unhandled_errors": 0,
    "last_keepalive_ok": True,
    "last_keepalive_at": 0,
    "last_check_at": 0,
    "last_error": "",
    "last_error_source": "",
}


def note_download_failure() -> None:
    """Increment failure counter so watchdog triggers early cookie/cache recovery."""
    global _download_failures
    _download_failures += 1


def reset_download_failures() -> None:
    global _download_failures
    _download_failures = 0


def get_health_snapshot() -> Dict[str, Any]:
    yt_cd = 0
    with contextlib.suppress(Exception):
        from AnnieXMedia.utils.downloader import get_yt_bot_cooldown_sec

        yt_cd = int(get_yt_bot_cooldown_sec())
    return {
        "uptime_sec": int(time.time() - _START_TS),
        "db_ok": bool(health_state["db_ok"]),
        "bot_connected": bool(health_state["bot_connected"]),
        "assistants_online": int(health_state["assistants_online"]),
        "recoveries": int(health_state["recoveries"]),
        "auto_healed_errors": int(health_state["auto_healed_errors"]),
        "ghost_calls_healed": int(health_state["ghost_calls_healed"]),
        "stalled_calls_healed": int(health_state["stalled_calls_healed"]),
        "idle_cleanups": int(health_state["idle_cleanups"]),
        "pressure_cleanups": int(health_state["pressure_cleanups"]),
        "storage_cleanups": int(health_state["storage_cleanups"]),
        "storage_backups": int(health_state["storage_backups"]),
        "last_storage_cleanup_at": int(health_state["last_storage_cleanup_at"]),
        "auto_updates": int(health_state["auto_updates"]),
        "last_ram_pct": float(health_state["last_ram_pct"]),
        "last_free_mb": float(health_state["last_free_mb"]),
        "last_rss_mb": float(health_state["last_rss_mb"]),
        "last_disk_pct": float(health_state["last_disk_pct"]),
        "last_disk_free_mb": float(health_state["last_disk_free_mb"]),
        "last_disk_total_mb": float(health_state["last_disk_total_mb"]),
        "last_app_storage_mb": float(health_state["last_app_storage_mb"]),
        "consecutive_download_errors": int(_download_failures),
        "yt_bot_cooldown_sec": yt_cd,
        "last_idle_cleanup_at": int(health_state["last_idle_cleanup_at"]),
        "unhandled_errors": int(health_state["unhandled_errors"]),
        "last_keepalive_ok": bool(health_state["last_keepalive_ok"]),
        "last_check_at": int(health_state["last_check_at"]),
        "last_error": str(health_state.get("last_error") or "")[:180],
        "last_error_source": str(health_state.get("last_error_source") or "")[:40],
    }


async def _notify_logger(msg: str) -> None:
    global _last_alert_ts
    now = time.time()
    if now - _last_alert_ts < _ALERT_COOLDOWN_SEC or not config.LOGGER_ID:
        return
    try:
        from AnnieXMedia import app

        if getattr(app, "id", 0) and getattr(app, "is_connected", False):
            _last_alert_ts = now
            await app.send_message(config.LOGGER_ID, msg[:3800], parse_mode=ParseMode.HTML)
    except Exception:
        pass


def _should_attempt_error_heal(key: str, cooldown: float = _ERROR_HEAL_COOLDOWN_SEC) -> bool:
    now = time.time()
    if len(_error_heal_cooldowns) > 256:
        cutoff = now - 300.0
        for k in list(_error_heal_cooldowns.keys()):
            if _error_heal_cooldowns[k] < cutoff:
                _error_heal_cooldowns.pop(k, None)
    last = _error_heal_cooldowns.get(key, 0.0)
    if (now - last) < cooldown:
        return False
    _error_heal_cooldowns[key] = now
    return True


def _get_client_heal_lock() -> asyncio.Lock:
    global _client_heal_lock
    if _client_heal_lock is None:
        _client_heal_lock = asyncio.Lock()
    return _client_heal_lock


def _get_storage_clean_lock() -> asyncio.Lock:
    global _storage_clean_lock
    if _storage_clean_lock is None:
        _storage_clean_lock = asyncio.Lock()
    return _storage_clean_lock


def _extract_error_chat_id(chat_id: Optional[int], source: str) -> Optional[int]:
    if isinstance(chat_id, int) and not isinstance(chat_id, bool) and chat_id != 0:
        return chat_id
    tail = str(source or "").rsplit("_", 1)[-1]
    if tail.lstrip("-").isdigit():
        with contextlib.suppress(ValueError):
            val = int(tail)
            if val != 0:
                return val
    return None


async def _auto_resolve_error(exc: BaseException, source: str, chat_id: Optional[int]) -> None:
    """Classify runtime exceptions and execute automatic self-healing actions."""
    global _last_reconnect_heal_ts, _download_failures
    try:
        err_name = type(exc).__name__
        err_low = str(exc).lower()
        cid = _extract_error_chat_id(chat_id, source)
        src_low = str(source or "").lower()

        # 0. Permanent Telegram auth revocation -> mark revoked slot and stop retries
        if is_permanent_auth_error(exc):
            slot_idx: Optional[int] = None
            for part in str(source or "").replace(":", "_").split("_"):
                if part.isdigit():
                    cand = int(part)
                    if 1 <= cand <= 5:
                        slot_idx = cand
                        break
            await mark_assistant_revoked(slot_idx, exc, source=source)
            health_state["auto_healed_errors"] += 1
            return

        # 0b. Telegram FloodWait -> record adaptive backoff cleanly without killing clients
        if err_name == "FloodWait" or "flood_wait" in err_low:
            wait_s = int(getattr(exc, "value", 0) or 0)
            if _should_attempt_error_heal(f"fw:{source}", cooldown=max(5.0, min(float(wait_s), 60.0))):
                log.info(f"🛡️ Auto-backed off FloodWait ({wait_s}s) in {source}")
                health_state["auto_healed_errors"] += 1
            return

        # 1. Stale Voice Chat / missing group call session -> clear call + queue cleanly
        if err_name in ("NoActiveGroupCall", "GroupCallNotFoundError", "NotInCallError") or (
            err_name == "ConnectionNotFound" and ("call" in src_low or "vc" in src_low or cid)
        ) or ("group call" in err_low and ("not found" in err_low or "inactive" in err_low)):
            if cid and _should_attempt_error_heal(f"vc:{cid}"):
                from AnnieXMedia.core.call import StreamController

                if not StreamController._lock_for(cid).locked():
                    await StreamController.stop_stream(cid)
                    health_state["auto_healed_errors"] += 1
                    health_state["recoveries"] += 1
                    log.info(f"🩹 Auto-healed stale VC state in {cid} after {err_name}")
            return

        # 2. Invalid/expired peer or invite cache -> flush per-chat cached bindings
        if err_name in ("PeerIdInvalid", "InviteHashExpired", "ChannelInvalid", "ChannelPrivate", "UsernameInvalid"):
            if cid and _should_attempt_error_heal(f"peer:{cid}"):
                from AnnieXMedia.utils import database as udb

                udb.assistantdict.pop(cid, None)
                udb.channelconnect.pop(cid, None)
                with contextlib.suppress(Exception):
                    from AnnieXMedia.utils.decorators import play as play_dec

                    play_dec.links.pop(cid, None)
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core import assistant_helper

                    assistant_helper._invite_links.pop(cid, None)
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core import webapp_api

                    webapp_api._CHAT_TITLES_CACHE.pop(cid, None)
                    for k in [k for k in webapp_api._CHAT_ACCESS_CACHE if k[0] == cid]:
                        webapp_api._CHAT_ACCESS_CACHE.pop(k, None)
                health_state["auto_healed_errors"] += 1
                health_state["recoveries"] += 1
                log.info(f"🩹 Auto-cleared stale peer/assistant cache for chat {cid}")
            return

        # 3. YouTube/media extraction failures -> note failure and refresh caches/cookies on threshold
        is_dl_src = any(tok in src_low for tok in ("download", "youtube", "yt", "stream", "call", "prefetch"))
        is_yt_auth_err = (
            "sign in" in err_low
            or "not a bot" in err_low
            or "confirm you" in err_low
            or "cookies" in err_low
            or "http error 403" in err_low
            or ("403 forbidden" in err_low and is_dl_src)
        )
        if (
            err_name in ("NoAudioSourceFound", "NoVideoSourceFound", "DownloadError", "ExtractorError")
            or is_yt_auth_err
            or "http error 429" in err_low
        ):
            if is_yt_auth_err:
                _download_failures = max(_download_failures, 3)
                with contextlib.suppress(Exception):
                    from AnnieXMedia.utils.downloader import note_yt_bot_block

                    note_yt_bot_block()
            else:
                note_download_failure()
            if _should_attempt_error_heal("yt_cache", cooldown=60.0):
                await _refresh_cookies_and_caches_if_needed()
                health_state["auto_healed_errors"] += 1
            return

        # 4. MongoDB transient disconnection -> verify connection, indexes & pending restore
        if (
            isinstance(exc, PyMongoError)
            or err_name in ("AutoReconnect", "ServerSelectionTimeoutError", "NetworkTimeout", "ConnectionFailure")
            or src_low.startswith("db:")
            or "mongodb" in err_low
            or "serverselection" in err_low
        ):
            if _should_attempt_error_heal("mongo_reconnect", cooldown=20.0):
                try:
                    await asyncio.wait_for(_mongo_async_.admin.command("ping"), timeout=6.0)
                    was_down = not bool(health_state.get("db_ok", True))
                    health_state["db_ok"] = True
                    health_state["auto_healed_errors"] += 1
                    health_state["recoveries"] += 1
                    if was_down:
                        with contextlib.suppress(Exception):
                            await ensure_indexes()
                        with contextlib.suppress(Exception):
                            from AnnieXMedia.core.vc_state import restore_vc_sessions

                            await restore_vc_sessions()
                        with contextlib.suppress(Exception):
                            from AnnieXMedia.plugins.Manager.promote import restore_pending_tempadmins

                            await restore_pending_tempadmins()
                    log.info("🩹 Auto-healed MongoDB connection health probe.")
                except Exception:
                    health_state["db_ok"] = False
            return

        # 5. External HTTP transport errors -> reset pooled HTTP session without tearing down on app API handler errors
        if isinstance(exc, (aiohttp.ClientError, asyncio.TimeoutError)) and (
            isinstance(exc, aiohttp.ClientError)
            or any(tok in src_low for tok in ("http", "lrclib", "carbon", "saavn", "audius", "youtube", "downloader"))
        ):
            if _should_attempt_error_heal("http_pool_reset", cooldown=30.0):
                with contextlib.suppress(Exception):
                    await close_http_session()
                    health_state["auto_healed_errors"] += 1
                    log.info(f"🩹 Reset HTTP client pool after {err_name} ({source})")
            return

        # 6. Disconnected Telegram client / socket timeouts -> serialize reconnect under lock
        if (
            isinstance(exc, (ConnectionError, TimeoutError, asyncio.TimeoutError, BrokenPipeError))
            or err_name in ("ConnectionNotFound", "TelegramServerError", "Timeout")
            or "not been started" in err_low
            or "not connected" in err_low
            or "connection lost" in err_low
        ):
            now = time.time()
            if (now - _last_reconnect_heal_ts) >= _RECONNECT_COOLDOWN_SEC:
                _last_reconnect_heal_ts = now
                await _check_and_heal_bot()
                await _check_and_heal_assistants()
                health_state["auto_healed_errors"] += 1
                log.info(f"🩹 Triggered early client connection recovery after {err_name} ({source})")
            return
    except Exception:
        pass


def report_and_heal_error(
    exc: BaseException | str,
    source: str = "runtime",
    chat_id: Optional[int] = None,
) -> None:
    """Record a runtime error and schedule non-blocking automatic resolution."""
    err_obj = exc if isinstance(exc, BaseException) else RuntimeError(str(exc or "Unknown runtime error"))
    if isinstance(err_obj, asyncio.CancelledError):
        return
    if isinstance(exc, BaseException):
        already = False
        with contextlib.suppress(TypeError):
            already = exc in _reported_excs
            if not already:
                _reported_excs.add(exc)
        if already:
            return
    clean_msg = redact_secrets(str(err_obj) or type(err_obj).__name__)[:240]
    health_state["unhandled_errors"] += 1
    health_state["last_error"] = clean_msg
    health_state["last_error_source"] = str(source)[:64]

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return

    from AnnieXMedia.core.tasks import spawn_task

    spawn_task(_auto_resolve_error(err_obj, source, chat_id), name=f"heal_err_{source}")


def install_loop_exception_handler(loop: Optional[asyncio.AbstractEventLoop] = None) -> None:
    """Prevent uncaught task exceptions from destabilizing the event loop and trigger auto-heal."""
    target_loop = loop or asyncio.get_running_loop()

    def _handler(_loop: asyncio.AbstractEventLoop, context: Dict[str, Any]) -> None:
        exc = context.get("exception")
        if isinstance(exc, asyncio.CancelledError):
            return
        raw_msg = str(exc or context.get("message") or "Unknown async error")
        clean_msg = redact_secrets(raw_msg)[:300]
        log.warning(f"🛡️ Self-Heal caught async error: {clean_msg}")
        report_and_heal_error(exc or RuntimeError(clean_msg), source="event_loop")

    target_loop.set_exception_handler(_handler)


async def _check_and_heal_bot() -> bool:
    global _bot_down_streak
    if _yielded_session:
        return False
    async with _get_client_heal_lock():
        if _yielded_session:
            return False
        from AnnieXMedia import app

        try:
            is_init = getattr(app, "is_initialized", None)
            if not getattr(app, "is_connected", False):
                log.warning("🛡️ Bot client disconnected; attempting reconnect...")
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(app.disconnect(), timeout=4.0)
                if is_init is False:
                    await asyncio.wait_for(app.start(), timeout=20.0)
                else:
                    await asyncio.wait_for(app.connect(), timeout=12.0)
                health_state["recoveries"] += 1
            elif is_init is False:
                await asyncio.wait_for(app.start(), timeout=20.0)
                health_state["recoveries"] += 1

            me = await asyncio.wait_for(app.get_me(), timeout=10.0)
            if me:
                app.id = me.id
                app.username = me.username
            _bot_down_streak = 0
            health_state["bot_connected"] = True
            if not getattr(app, "_logger_boot_announced", True):
                with contextlib.suppress(Exception):
                    await app.announce_logger_boot()
            return True
        except FloodWait as fw:
            wait_s = int(getattr(fw, "value", 0) or 0)
            health_state["last_error"] = f"Bot probe FloodWait {wait_s}s"
            log.warning(f"🛡️ Bot health probe hit FloodWait ({wait_s}s); keeping session alive.")
            return False
        except Exception as exc:
            _bot_down_streak += 1
            health_state["bot_connected"] = False
            health_state["last_error"] = redact_secrets(str(exc))[:240]
            log.warning(
                f"🛡️ Bot health probe failed ({_bot_down_streak}/{_MAX_BOT_DOWN_STREAK}): {health_state['last_error']}"
            )
            if _bot_down_streak >= _MAX_BOT_DOWN_STREAK:
                log.error("🛡️ Bot stayed unrecoverable across max retries; releasing lease and exiting cleanly.")
                await release_instance_lease()
                try:
                    os.kill(os.getpid(), signal.SIGTERM)
                except Exception:
                    os._exit(1)
            return False


def has_yielded_session() -> bool:
    """Return True once this container has handed off its Telegram session to an incoming instance."""
    return _yielded_session


async def _yield_telegram_session(reason: str = "handover", settle_sec: float = 2.5) -> None:
    """Disconnect Telegram bot and assistants cleanly before releasing the shared session lock."""
    global _yielded_session, _yield_lock, _yield_exit_handle
    if _yield_lock is None:
        _yield_lock = asyncio.Lock()
    async with _yield_lock:
        if _yielded_session:
            return
        _yielded_session = True
        log.info(f"🔄 Handing over Telegram session cleanly ({reason})...")
        health_state["bot_connected"] = False
        health_state["assistants_online"] = 0

        from AnnieXMedia import app, userbot
        from AnnieXMedia.core.call import StreamController

        with contextlib.suppress(Exception):
            from AnnieXMedia.core.track_cache import offload_downloads_to_tg_and_mongo

            await asyncio.wait_for(
                offload_downloads_to_tg_and_mongo(max_files=3, deadline_sec=3.5),
                timeout=4.5,
            )

        for step in (StreamController.stop, userbot.stop, app.stop):
            with contextlib.suppress(Exception):
                await asyncio.wait_for(step(), timeout=6.0)
        if settle_sec > 0:
            await asyncio.sleep(settle_sec)
        await release_instance_lease()
        with contextlib.suppress(RuntimeError):
            if _yield_exit_handle is None:
                _yield_exit_handle = asyncio.get_running_loop().call_later(
                    15.0, lambda: os.kill(os.getpid(), signal.SIGTERM)
                )
        log.info("🤝 Telegram session released cleanly; waiting for container termination.")


async def acquire_instance_lease(max_wait_sec: float = _LEASE_WAIT_SEC) -> None:
    """Signal any active instance to step down and wait until the shared Telegram lease is free."""
    global _yielded_session
    _yielded_session = False
    col = _mongo_async_.Annie.runtime_locks
    deadline = time.monotonic() + max(0.0, float(max_wait_sec))
    wait_logged = False
    handover_sent_to = ""
    db_errs = 0

    while True:
        now = time.time()
        try:
            doc = await asyncio.wait_for(col.find_one({"_id": _LEASE_DOC_ID}), timeout=4.0)
            db_errs = 0
            if not isinstance(doc, dict):
                break
            owner = str(doc.get("owner") or "")
            updated_at = float(doc.get("updated_at") or 0.0)
            if not owner or owner == _INSTANCE_ID or (now - updated_at) >= _LEASE_TTL_SEC:
                break
            if time.monotonic() >= deadline:
                break
            if handover_sent_to != owner:
                handover_sent_to = owner
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(
                        col.update_one(
                            {"_id": _LEASE_DOC_ID, "owner": owner},
                            {"$set": {"handover_to": _INSTANCE_ID, "handover_at": now}},
                        ),
                        timeout=3.0,
                    )
            if not wait_logged:
                wait_logged = True
                log.info("⏳ Waiting for previous container to release Telegram session lock...")
        except Exception:
            db_errs += 1
            if db_errs >= 3 or time.monotonic() >= deadline:
                break
        await asyncio.sleep(1.0)

    claim = {
        "owner": _INSTANCE_ID,
        "updated_at": time.time(),
        "handover_to": "",
        "handover_at": 0.0,
    }
    stale_cutoff = claim["updated_at"] - _LEASE_TTL_SEC
    with contextlib.suppress(Exception):
        res = await asyncio.wait_for(
            col.update_one(
                {
                    "_id": _LEASE_DOC_ID,
                    "$or": [
                        {"owner": _INSTANCE_ID},
                        {"owner": {"$in": ["", None]}},
                        {"updated_at": {"$lte": stale_cutoff}},
                    ],
                },
                {"$set": claim},
            ),
            timeout=4.0,
        )
        if getattr(res, "matched_count", 0) == 0:
            try:
                await asyncio.wait_for(col.insert_one({"_id": _LEASE_DOC_ID, **claim}), timeout=4.0)
            except Exception:
                # Re-try conditional takeover once if concurrent boot lost insert race on stale record
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(
                        col.update_one(
                            {
                                "_id": _LEASE_DOC_ID,
                                "$or": [
                                    {"owner": _INSTANCE_ID},
                                    {"owner": {"$in": ["", None]}},
                                    {"updated_at": {"$lte": time.time() - _LEASE_TTL_SEC}},
                                ],
                            },
                            {"$set": claim},
                        ),
                        timeout=4.0,
                    )


async def renew_instance_lease() -> bool:
    """Refresh container lease heartbeat and yield immediately if a newer instance requests handover."""
    if _yielded_session:
        return False
    try:
        col = _mongo_async_.Annie.runtime_locks
        doc = await asyncio.wait_for(col.find_one({"_id": _LEASE_DOC_ID}), timeout=4.0)
        now = time.time()
        if isinstance(doc, dict):
            owner = str(doc.get("owner") or "")
            if owner and owner != _INSTANCE_ID:
                await _yield_telegram_session(reason=f"lease_lost:{owner[:8]}")
                return False
            handover_to = str(doc.get("handover_to") or "")
            handover_at = float(doc.get("handover_at") or 0.0)
            if handover_to and handover_to != _INSTANCE_ID and (now - handover_at) < 120.0:
                await _yield_telegram_session(reason=f"incoming {handover_to[:8]}")
                return False
        else:
            await asyncio.wait_for(
                col.update_one(
                    {"_id": _LEASE_DOC_ID},
                    {"$set": {"owner": _INSTANCE_ID, "updated_at": now, "handover_to": "", "handover_at": 0.0}},
                    upsert=True,
                ),
                timeout=4.0,
            )
            return True
        await asyncio.wait_for(
            col.update_one(
                {"_id": _LEASE_DOC_ID, "owner": _INSTANCE_ID},
                {"$set": {"updated_at": now}},
                upsert=False,
            ),
            timeout=4.0,
        )
        return True
    except Exception:
        return False


async def release_instance_lease() -> None:
    """Release container lease immediately on clean shutdown so rolling deploys never overlap."""
    with contextlib.suppress(Exception):
        col = _mongo_async_.Annie.runtime_locks
        await asyncio.wait_for(
            col.delete_one({"_id": _LEASE_DOC_ID, "owner": _INSTANCE_ID}),
            timeout=3.0,
        )


async def _lease_heartbeat_loop() -> None:
    while not _yielded_session:
        await renew_instance_lease()
        if _yielded_session:
            break
        await asyncio.sleep(_LEASE_HEARTBEAT_SEC)


def start_lease_heartbeat() -> None:
    """Start rapid MongoDB lease heartbeat right after acquire_instance_lease succeeds."""
    global _lease_task
    if _yielded_session:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _lease_task is None or _lease_task.done():
        _lease_task = loop.create_task(_lease_heartbeat_loop(), name="session-lease-heartbeat")


async def stop_lease_heartbeat() -> None:
    global _lease_task
    if _lease_task is not None and not _lease_task.done():
        _lease_task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await _lease_task
    _lease_task = None


async def _check_and_heal_assistants() -> int:
    if _yielded_session:
        return 0
    async with _get_client_heal_lock():
        if _yielded_session:
            return 0
        from AnnieXMedia import userbot
        from AnnieXMedia.core import userbot as userbot_mod
        from AnnieXMedia.core.call import StreamController

        online = 0
        ub_slots = (userbot.one, userbot.two, userbot.three, userbot.four, userbot.five)
        pt_slots = (
            StreamController.one,
            StreamController.two,
            StreamController.three,
            StreamController.four,
            StreamController.five,
        )
        for idx, (ub, pt) in enumerate(zip(ub_slots, pt_slots), 1):
            if ub is None or idx in _revoked_assistants:
                continue
            try:
                reconnected = False
                is_init = getattr(ub, "is_initialized", None)
                if not getattr(ub, "is_connected", False):
                    log.warning(f"🛡️ Assistant {idx} disconnected; reconnecting...")
                    if not is_init:
                        await asyncio.wait_for(ub.start(), timeout=30.0)
                    else:
                        try:
                            await asyncio.wait_for(ub.connect(), timeout=15.0)
                        except Exception:
                            with contextlib.suppress(Exception):
                                await asyncio.wait_for(ub.disconnect(), timeout=5.0)
                            await asyncio.wait_for(ub.start(), timeout=30.0)
                    reconnected = True
                elif is_init is False:
                    await asyncio.wait_for(ub.start(), timeout=30.0)
                    reconnected = True

                if reconnected or not getattr(ub, "id", None):
                    me = await asyncio.wait_for(ub.get_me(), timeout=10.0)
                    ub.id, ub.name, ub.username = me.id, me.first_name, me.username
                    if idx not in userbot_mod.assistants:
                        userbot_mod.assistants.append(idx)
                    if me.id not in userbot_mod.assistantids:
                        userbot_mod.assistantids.append(me.id)

                if pt is not None:
                    pt_running = getattr(pt, "_is_running", None)
                    if reconnected or pt_running is False:
                        with contextlib.suppress(Exception):
                            await asyncio.wait_for(pt.start(), timeout=15.0)
                if reconnected:
                    health_state["recoveries"] += 1
                online += 1
            except FloodWait as fw:
                wait_s = int(getattr(fw, "value", 0) or 0)
                log.warning(f"🛡️ Assistant {idx} reconnect FloodWait ({wait_s}s); waiting next cycle.")
            except Exception as exc:
                err_name = type(exc).__name__
                err_txt = redact_secrets(f"{err_name}: {exc}")[:200]
                if is_permanent_auth_error(exc):
                    await mark_assistant_revoked(idx, exc, source="assistant")
                else:
                    health_state["last_error"] = err_txt
                    health_state["last_error_source"] = f"assistant_{idx}"
                    log.warning(f"🛡️ Assistant {idx} reconnect skipped: {err_txt}")
        health_state["assistants_online"] = online
        return online


async def _heal_calls_and_queues() -> None:
    from AnnieXMedia.core.call import StreamController, _clear_
    from AnnieXMedia.misc import db
    from AnnieXMedia.utils.database import get_active_chats, group_assistant, is_music_playing

    now = time.time()
    active_ids = set(await get_active_chats())

    # 1. Clean ghost active chats that have no queue, no active PyTgCalls session, and no held lock
    for cid in list(active_ids):
        if StreamController._lock_for(cid).locked():
            _ghost_ticks.pop(cid, None)
            continue
        has_q = bool(db.get(cid))
        in_calls = cid in StreamController.active_calls
        if not has_q and not in_calls:
            _ghost_ticks[cid] = _ghost_ticks.get(cid, 0) + 1
            if _ghost_ticks[cid] >= _GHOST_CONFIRM_TICKS:
                _ghost_ticks.pop(cid, None)
                with contextlib.suppress(Exception):
                    async with StreamController._lock_for(cid):
                        if not db.get(cid) and cid not in StreamController.active_calls:
                            await _clear_(cid)
                            health_state["ghost_calls_healed"] += 1
                            health_state["recoveries"] += 1
                            log.info(f"🛡️ Cleared ghost active call state for chat {cid}")
        else:
            _ghost_ticks.pop(cid, None)

    # 1b. Release leaked PyTgCalls sessions where queue is empty and no lock is mid-join
    for cid in list(StreamController.active_calls):
        if StreamController._lock_for(cid).locked():
            _leaked_call_ticks.pop(cid, None)
            continue
        if not db.get(cid):
            _leaked_call_ticks[cid] = _leaked_call_ticks.get(cid, 0) + 1
            if _leaked_call_ticks[cid] >= _GHOST_CONFIRM_TICKS:
                _leaked_call_ticks.pop(cid, None)
                with contextlib.suppress(Exception):
                    await StreamController.stop_stream(cid)
                    health_state["ghost_calls_healed"] += 1
                    health_state["recoveries"] += 1
                    log.info(f"🛡️ Released leaked empty Voice Chat session for {cid}")
        else:
            _leaked_call_ticks.pop(cid, None)

    for cid in list(_leaked_call_ticks.keys()):
        if cid not in StreamController.active_calls:
            _leaked_call_ticks.pop(cid, None)

    # 2. Heal streams stalled past song end where StreamEnded update was dropped
    for cid in list(active_ids):
        if StreamController._lock_for(cid).locked():
            _overtime_since.pop(cid, None)
            continue
        playing = db.get(cid)
        if not playing or not isinstance(playing, list) or not isinstance(playing[0], dict):
            _overtime_since.pop(cid, None)
            continue
        try:
            if not await is_music_playing(cid):
                _overtime_since.pop(cid, None)
                continue
            dur = int(playing[0].get("seconds") or 0)
            played = int(playing[0].get("played") or 0)
            started_at = float(playing[0].get("played_started_at") or 0.0)
        except (TypeError, ValueError):
            _overtime_since.pop(cid, None)
            continue

        from AnnieXMedia.core.call import get_audio_settings

        spd = float(playing[0].get("speed") or get_audio_settings(cid).get("speed") or 1.0)
        spd = max(0.5, min(2.0, spd))
        eff_dur = int(dur / spd) if dur > 0 else 0
        elapsed = (now - started_at) if started_at > 0 else float(played)
        is_overtime = False
        if dur > 0:
            # Handle both seeker reaching duration (even on speed < 1.0) and wall-clock elapsed past effective duration
            if played >= dur and elapsed >= max(eff_dur, 10):
                is_overtime = True
            elif eff_dur > 0 and started_at > 0 and elapsed >= (eff_dur + _STALL_OVERTIME_SEC):
                is_overtime = True

        if is_overtime:
            track_tok = id(playing[0])
            prev_obs = _overtime_since.get(cid)
            if prev_obs is None or prev_obs[0] != track_tok:
                _overtime_since[cid] = (track_tok, now)
                continue
            since = prev_obs[1]
            if now - since >= _STALL_OVERTIME_SEC or (started_at > 0 and elapsed >= (eff_dur + _STALL_OVERTIME_SEC)):
                _overtime_since.pop(cid, None)
                if StreamController._lock_for(cid).locked():
                    continue
                try:
                    assistant = await group_assistant(StreamController, cid)
                    if assistant is None:
                        async with StreamController._lock_for(cid):
                            await _clear_(cid)
                    else:
                        await StreamController.play(assistant, cid)
                    health_state["stalled_calls_healed"] += 1
                    health_state["recoveries"] += 1
                    log.warning(f"🛡️ Healed stalled stream transition in chat {cid}")
                    await _notify_logger(f"🛡️ <b>Self-Heal:</b> Recovered stalled stream in <code>{cid}</code>.")
                except Exception as exc:
                    log.warning(f"🛡️ Failed stalled stream recovery in {cid}: {redact_secrets(str(exc))[:160]}")
        else:
            _overtime_since.pop(cid, None)

    # Refresh periodic VC snapshots for active chats and prune stale tracking keys
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.vc_state import schedule_snapshot_save

        for cid in active_ids:
            if cid in db and db[cid]:
                schedule_snapshot_save(cid, force=False)

    for cid in list(_ghost_ticks.keys()):
        if cid not in active_ids:
            _ghost_ticks.pop(cid, None)
    for cid in list(_overtime_since.keys()):
        if cid not in active_ids:
            _overtime_since.pop(cid, None)

    # Prune empty or dead orphaned queues not belonging to any active VC
    for cid in list(db.keys()):
        if cid in active_ids or cid in StreamController.active_calls or StreamController._lock_for(cid).locked():
            _orphan_queue_ticks.pop(cid, None)
            continue
        if db.get(cid) == []:
            db.pop(cid, None)
            _orphan_queue_ticks.pop(cid, None)
        else:
            _orphan_queue_ticks[cid] = _orphan_queue_ticks.get(cid, 0) + 1
            if _orphan_queue_ticks[cid] >= (_GHOST_CONFIRM_TICKS + 1):
                popped_orphans = db.pop(cid, None)
                _orphan_queue_ticks.pop(cid, None)
                if popped_orphans:
                    with contextlib.suppress(Exception):
                        from AnnieXMedia.utils.stream.autoclear import auto_clean

                        await auto_clean(popped_orphans)
    for cid in list(_orphan_queue_ticks.keys()):
        if cid not in db:
            _orphan_queue_ticks.pop(cid, None)


async def _refresh_cookies_and_caches_if_needed() -> None:
    global _last_cookie_refresh_ts, _last_cookie_err_refresh_ts, _download_failures
    now = time.time()
    due_errors = _download_failures >= 3 and (now - _last_cookie_err_refresh_ts) >= _COOKIE_ERR_COOLDOWN
    due_periodic = bool(config.COOKIE_URL) and (now - _last_cookie_refresh_ts) >= _COOKIE_REFRESH_SEC

    if due_errors:
        _download_failures = 0
        _last_cookie_err_refresh_ts = now
        with contextlib.suppress(Exception):
            from AnnieXMedia.platforms.Youtube import clear_youtube_caches

            await clear_youtube_caches()
            health_state["recoveries"] += 1
            log.info("🛡️ Cleared YouTube extractor/metadata caches after repeated download errors.")

    if not config.COOKIE_URL or not (due_periodic or due_errors):
        return
    try:
        from AnnieXMedia.utils.cookie_handler import fetch_and_store_cookies

        await fetch_and_store_cookies()
        _last_cookie_refresh_ts = now
        health_state["cookie_refreshes"] += 1
        log.info("🛡️ YouTube cookies refreshed automatically.")
    except Exception as exc:
        # Retry sooner on failure (_COOKIE_ERR_COOLDOWN window) instead of blocking 6h
        _last_cookie_refresh_ts = max(_last_cookie_refresh_ts, now - (_COOKIE_REFRESH_SEC - _COOKIE_ERR_COOLDOWN))
        log.debug(f"🛡️ Cookie auto-refresh skipped: {redact_secrets(str(exc))[:160]}")


async def _check_and_heal_runtime_services() -> None:
    """Verify web server & core background tasks remain alive and restart if stopped."""
    from AnnieXMedia.core import server

    if server._server is None or not server._server.is_serving():
        log.warning("🛡️ Web server stopped unexpectedly; restarting HTTP server...")
        if await server.start_web_server():
            health_state["recoveries"] += 1

    try:
        from AnnieXMedia.plugins.misc.seeker import ensure_timer_running

        if ensure_timer_running():
            health_state["recoveries"] += 1
            log.info("🛡️ Restarted playback seeker timer task.")
    except Exception:
        pass

    try:
        from AnnieXMedia.plugins.misc.autoleave import ensure_autoleave_tasks

        if ensure_autoleave_tasks():
            health_state["recoveries"] += 1
            log.info("🛡️ Restarted autoleave/autoend background tasks.")
    except Exception:
        pass

    try:
        from AnnieXMedia.plugins.admins.callback import ensure_markup_timer_running

        if ensure_markup_timer_running():
            health_state["recoveries"] += 1
            log.info("🛡️ Restarted inline player markup updater task.")
    except Exception:
        pass

    try:
        from AnnieXMedia.plugins.sudo.backup import ensure_backup_task

        if ensure_backup_task():
            health_state["recoveries"] += 1
            log.info("🛡️ Restarted daily backup scheduler task.")
    except Exception:
        pass

    try:
        from AnnieXMedia.plugins.misc.broadcast import ensure_broadcast_clean_running

        if ensure_broadcast_clean_running():
            health_state["recoveries"] += 1
            log.info("🛡️ Restarted broadcast admin-cache refresher task.")
    except Exception:
        pass


def _trim_dict_to(
    d: dict,
    limit: int = _MAX_CACHE_KEYS,
    *,
    protected_keys: Optional[set] = None,
    skip_locked: bool = False,
) -> int:
    trimmed = 0
    if len(d) <= limit:
        return 0
    for k in list(d.keys()):
        if len(d) <= limit:
            break
        if protected_keys and k in protected_keys:
            continue
        if skip_locked:
            val = d.get(k)
            if val is not None and hasattr(val, "locked") and val.locked():
                continue
        d.pop(k, None)
        trimmed += 1
    return trimmed


def _prune_runtime_artifacts(
    now: float,
    prune_media: bool = True,
    protected_paths: Optional[set[str]] = None,
    max_age_seconds: int = 10800,
    max_total_bytes: int = 450 * 1024 * 1024,
) -> None:
    """Truncate oversized error log and remove stale temp artifacts in cache."""
    if prune_media:
        prune_storage_cache(
            max_age_seconds=max_age_seconds,
            max_total_bytes=max_total_bytes,
            protected_paths=protected_paths,
        )
    err_log = "ignored_errors.log"
    try:
        if os.path.isfile(err_log) and os.path.getsize(err_log) > _MAX_DEBUG_LOG_BYTES:
            with open(err_log, "w", encoding="utf-8"):
                pass
    except OSError:
        pass
    if os.path.isdir("cache"):
        try:
            with os.scandir("cache") as entries:
                for entry in entries:
                    if entry.is_file(follow_symlinks=False) and entry.name.endswith((".txt", ".ogg", ".wav")):
                        try:
                            if (now - entry.stat().st_mtime) > 3600:
                                os.remove(entry.path)
                        except OSError:
                            pass
        except OSError:
            pass


def _read_rss_mb() -> float:
    """Return current Python process RSS in MiB using /proc/self/statm."""
    try:
        with open("/proc/self/statm", encoding="utf-8") as sf:
            parts = sf.read().split()
        if len(parts) >= 2 and parts[1].isdigit():
            return (int(parts[1]) * os.sysconf("SC_PAGE_SIZE")) / (1024 * 1024)
    except (OSError, ValueError):
        pass
    return 0.0


def _read_cgroup_inactive_file_bytes() -> int:
    try:
        with open("/sys/fs/cgroup/memory.stat", encoding="utf-8") as sf:
            for line in sf:
                parts = line.split()
                if len(parts) == 2 and parts[0] == "inactive_file" and parts[1].isdigit():
                    return int(parts[1])
    except OSError:
        pass
    return 0


def _read_container_metrics() -> Dict[str, Any]:
    """Return consistent container-aware RAM, usable Disk, Koyeb App Quota, and cache breakdown."""
    ram_pct = 0.0
    used_mb = 0.0
    total_mb = 512.0
    free_mb = 512.0
    ram_source = "cgroup"
    rss_mb = _read_rss_mb()
    disk_pct = 0.0
    disk_used_mb = 0.0
    disk_total_mb = 0.0
    disk_raw_total_mb = 0.0
    disk_free_mb = 0.0

    # Prefer container cgroup limits on PaaS (Koyeb/Docker) when finite, excluding reclaimable page cache
    try:
        for cur_path, max_path, is_v2 in (
            ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory.max", True),
            ("/sys/fs/cgroup/memory/memory.usage_in_bytes", "/sys/fs/cgroup/memory/memory.limit_in_bytes", False),
        ):
            if os.path.isfile(cur_path) and os.path.isfile(max_path):
                with open(cur_path, encoding="utf-8") as cf, open(max_path, encoding="utf-8") as mf:
                    cur_raw = cf.read().strip()
                    max_raw = mf.read().strip()
                if cur_raw.isdigit() and max_raw.isdigit():
                    cur_b = int(cur_raw)
                    max_b = int(max_raw)
                    if is_v2:
                        cur_b = max(0, cur_b - _read_cgroup_inactive_file_bytes())
                    if 0 < max_b < (1 << 50):
                        ram_pct = min(100.0, (cur_b / max_b) * 100.0)
                        used_mb = cur_b / (1024 * 1024)
                        total_mb = max_b / (1024 * 1024)
                        free_mb = max(0.0, total_mb - used_mb)
                        break
    except OSError:
        pass

    if ram_pct == 0.0:
        ram_source = "proc_meminfo"
        try:
            meminfo: Dict[str, int] = {}
            with open("/proc/meminfo", encoding="utf-8") as f:
                for line in f:
                    if ":" in line:
                        k, rest = line.split(":", 1)
                        toks = rest.strip().split()
                        if toks and toks[0].isdigit():
                            meminfo[k] = int(toks[0])
            total_kb = meminfo.get("MemTotal", 0)
            avail_kb = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
            if total_kb > 0:
                used_kb = max(0, total_kb - avail_kb)
                total_mb = total_kb / 1024.0
                used_mb = used_kb / 1024.0
                free_mb = max(0.0, total_mb - used_mb)
                ram_pct = (used_mb / total_mb) * 100.0
        except OSError:
            pass

    # Use actual allocated blocks (f_blocks - f_bfree) and non-root free (f_bavail) so used + free == usable total
    try:
        st = os.statvfs(".")
        if st.f_blocks > 0:
            used_blocks = max(0, st.f_blocks - st.f_bfree)
            usable_blocks = used_blocks + st.f_bavail
            disk_raw_total_mb = (st.f_blocks * st.f_frsize) / (1024 * 1024)
            disk_used_mb = (used_blocks * st.f_frsize) / (1024 * 1024)
            disk_free_mb = (st.f_bavail * st.f_frsize) / (1024 * 1024)
            disk_total_mb = (usable_blocks * st.f_frsize) / (1024 * 1024)
            disk_pct = (disk_used_mb / disk_total_mb) * 100.0 if disk_total_mb > 0 else 0.0
    except OSError:
        pass

    app_storage = get_app_storage_breakdown()
    app_used_mb = float(app_storage.get("total_mb", 0.0))

    env_quota = os.getenv("APP_DISK_QUOTA_MB") or os.getenv("KOYEB_DISK_MB")
    app_quota_mb = 0.0
    if env_quota:
        with contextlib.suppress(ValueError):
            app_quota_mb = float(env_quota)
    if app_quota_mb <= 0.0:
        is_koyeb = any(os.getenv(k) for k in ("KOYEB_SERVICE_NAME", "KOYEB_REGION", "KOYEB_INSTANCE_ID"))
        if is_koyeb and total_mb <= 550.0:
            app_quota_mb = 2000.0
            app_quota_label = "ᴋᴏʏᴇʙ ғʀᴇᴇ 2ɢʙ"
        else:
            app_quota_mb = disk_total_mb if disk_total_mb > 0 else 2000.0
            app_quota_label = "ᴡᴏʀᴋsᴘᴀᴄᴇ"
    else:
        app_quota_label = f"ǫᴜᴏᴛᴀ {app_quota_mb:.0f}ᴍʙ"

    app_free_mb = max(0.0, app_quota_mb - app_used_mb)
    app_pct = min(100.0, (app_used_mb / app_quota_mb) * 100.0) if app_quota_mb > 0 else 0.0

    return {
        "ram_pct": ram_pct,
        "used_mb": used_mb,
        "total_mb": total_mb,
        "free_mb": free_mb,
        "ram_source": ram_source,
        "rss_mb": rss_mb,
        "disk_pct": disk_pct,
        "disk_used_mb": disk_used_mb,
        "disk_total_mb": disk_total_mb,
        "disk_raw_total_mb": disk_raw_total_mb,
        "disk_free_mb": disk_free_mb,
        "app_used_mb": app_used_mb,
        "app_free_mb": app_free_mb,
        "app_quota_mb": app_quota_mb,
        "app_pct": app_pct,
        "app_quota_label": app_quota_label,
        "app_storage": app_storage,
    }


def _read_system_pressure() -> tuple[float, float, float]:
    """Return (ram_used_pct, free_ram_mb, disk_used_pct) using container-aware stdlib probes."""
    m = _read_container_metrics()
    return float(m["ram_pct"]), float(m["free_mb"]), float(m["disk_pct"])


def _trim_all_runtime_caches(
    now: float,
    *,
    active_ids: Optional[set[int]] = None,
    aggressive: bool = False,
) -> int:
    """Bounded cleanup across in-memory DB mirrors, locks, and game/lyrics caches without breaking active sessions."""
    from AnnieXMedia.utils import database as udb

    active_set = set(active_ids or ())
    trimmed = 0
    for d_name in (
        "assistantdict",
        "autoplay",
        "mode_247",
        "count",
        "channelconnect",
        "langm",
        "loop",
        "nonadmin",
        "pause",
        "playmode",
        "playtype",
        "skipmode",
        "mute",
        "vquality_cache",
        "fairqueue_cache",
        "requestmode_cache",
        "autolevel_cache",
        "autotrim_cache",
        "cleanmode_cache",
        "blockedwords_cache",
        "autodj_cache",
        "welcomesong_cache",
        "cleanplay_cache",
        "autolyrics_cache",
    ):
        obj = getattr(udb, d_name, None)
        if isinstance(obj, dict):
            trimmed += _trim_dict_to(obj, protected_keys=active_set)

    for cfg_d, lim in ((config.adminlist, 2048), (config.lyrical, 2048), (config.confirmer, 1024)):
        if isinstance(cfg_d, dict):
            trimmed += _trim_dict_to(cfg_d, 512 if aggressive else lim)

    if isinstance(getattr(config, "autoclean", None), list) and len(config.autoclean) > 128:
        kept_ac = [
            p for p in config.autoclean
            if p and not str(p).startswith(("vid_", "live_", "index_")) and (str(p).startswith(("http://", "https://")) or os.path.exists(str(p)))
        ]
        if len(kept_ac) > 256:
            kept_ac = kept_ac[-256:]
        removed_ac = len(config.autoclean) - len(kept_ac)
        if removed_ac > 0:
            config.autoclean[:] = kept_ac
            trimmed += removed_ac

    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.admins.callback import checker, voter

        trimmed += _trim_dict_to(checker, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(voter, 512 if aggressive else 1024, protected_keys=active_set)
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.tools.reload import rel

        for k in list(rel.keys()):
            if rel[k] <= now:
                rel.pop(k, None)
                trimmed += 1
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.tools.fungames import (
            _RPS_SESSIONS,
            _WC_GAMES,
            _prune_rps,
            _prune_stale_wc,
        )

        before_rps, before_wc = len(_RPS_SESSIONS), len(_WC_GAMES)
        _prune_rps()
        _prune_stale_wc()
        trimmed += max(0, before_rps - len(_RPS_SESSIONS)) + max(0, before_wc - len(_WC_GAMES))
    with contextlib.suppress(Exception):
        from AnnieXMedia.core import vc_state

        trimmed += _trim_dict_to(vc_state._last_save_ts, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(vc_state._snap_locks, 512, protected_keys=active_set, skip_locked=True)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.call import (
            StreamController,
            autoend,
            chat_audio_flags,
            chat_audio_fx,
            chat_video_quality,
        )

        for k in list(StreamController._locks.keys()):
            if k not in StreamController.active_calls and k not in active_set and not StreamController._locks[k].locked():
                StreamController._locks.pop(k, None)
                trimmed += 1
        trimmed += _trim_dict_to(StreamController._last_transition_ts, 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(autoend, 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(chat_audio_fx, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(chat_audio_flags, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(chat_video_quality, 512 if aggressive else 1024, protected_keys=active_set)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core import party_sync
        from AnnieXMedia.plugins.admins.djmode import prune_pending_requests
        from AnnieXMedia.plugins.admins.voteskip import _VOTESKIP_STATE
        from AnnieXMedia.plugins.tools.social import _ACTIVE_LYRIC_QUIZ
        from AnnieXMedia.plugins.tools.songbattle import _ACTIVE_BATTLES

        trimmed += _trim_dict_to(_VOTESKIP_STATE, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(_ACTIVE_BATTLES, 64, protected_keys=active_set)
        trimmed += _trim_dict_to(_ACTIVE_LYRIC_QUIZ, 64, protected_keys=active_set)
        trimmed += _trim_dict_to(party_sync._WELCOME_COOLDOWN, 256, protected_keys=active_set)
        trimmed += _trim_dict_to(party_sync._AUTODJ_COUNTERS, 256, protected_keys=active_set)
        trimmed += _trim_dict_to(party_sync._LAST_PLAYER_MSG, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += prune_pending_requests()
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.webapp_api import _LYRICS_CACHE, _PLAY_LOCKS, _RATE_BUCKETS, _CHAT_ACCESS_CACHE

        for k in list(_LYRICS_CACHE.keys()):
            if aggressive or (now - _LYRICS_CACHE[k][0]) >= 3600:
                _LYRICS_CACHE.pop(k, None)
                trimmed += 1
        trimmed += _trim_dict_to(_RATE_BUCKETS, 512 if aggressive else 1024)
        trimmed += _trim_dict_to(_CHAT_ACCESS_CACHE, 512 if aggressive else 1024)
        trimmed += _trim_dict_to(_PLAY_LOCKS, 512, protected_keys=active_set, skip_locked=True)
    with contextlib.suppress(Exception):
        from AnnieXMedia.utils.decorators import play as play_dec

        trimmed += _trim_dict_to(play_dec.links, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(play_dec._play_cooldown, 512 if aggressive else 1024)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core import assistant_helper, prefetch
        from AnnieXMedia.core.call import StreamController

        for d_ref in (
            assistant_helper._invite_links,
            prefetch._recent_vidids,
            prefetch._recent_titles,
            prefetch._last_tracks,
            StreamController._fail_streaks,
        ):
            if isinstance(d_ref, dict):
                trimmed += _trim_dict_to(d_ref, 512 if aggressive else 1024, protected_keys=active_set)
        trimmed += _trim_dict_to(prefetch._autoplay_locks, 512, protected_keys=active_set, skip_locked=True)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.track_cache import trim_mem_cache

        trimmed += trim_mem_cache(256 if aggressive else 512)
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.misc import tts

        trimmed += _trim_dict_to(tts._voice_sessions, 512 if aggressive else 1024)
    with contextlib.suppress(Exception):
        from AnnieXMedia.mongo import pretenderdb

        trimmed += _trim_dict_to(pretenderdb._pretender_toggle_cache, 512 if aggressive else 1024, protected_keys=active_set)
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.tools import couples

        for k in [k for k, lk in list(couples._COUPLE_LOCKS.items()) if not lk.locked()][:256]:
            if len(couples._COUPLE_LOCKS) > 512:
                couples._COUPLE_LOCKS.pop(k, None)
                trimmed += 1
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.tools import clip, confess, livecaption

        trimmed += _trim_dict_to(clip._CLIP_COOLDOWNS, 256 if aggressive else 512, protected_keys=active_set)
        trimmed += _trim_dict_to(confess._CONFESS_COOLDOWN, 256 if aggressive else 512)
        trimmed += _trim_dict_to(livecaption._LAST_AUTO_CAPTION_MSG, 256 if aggressive else 512, protected_keys=active_set)
    return trimmed


_LIBC_HANDLE = None


def _trim_libc_heap() -> None:
    """Ask glibc to return unused heap arenas back to the OS (safe from worker thread)."""
    global _LIBC_HANDLE
    try:
        if _LIBC_HANDLE is None and sys.platform.startswith("linux"):
            _LIBC_HANDLE = ctypes.CDLL("libc.so.6")
        if _LIBC_HANDLE is not None and hasattr(_LIBC_HANDLE, "malloc_trim"):
            _LIBC_HANDLE.malloc_trim(0)
    except Exception:
        pass


def _release_os_memory() -> None:
    """Sync wrapper: collect Python garbage and trim C heap."""
    with contextlib.suppress(Exception):
        gc.collect()
    _trim_libc_heap()


async def _release_memory_async() -> None:
    """Run Python GC safely on the event loop thread, then trim C heap via worker thread."""
    with contextlib.suppress(Exception):
        gc.collect()
    with contextlib.suppress(Exception):
        await asyncio.to_thread(_trim_libc_heap)


def storage_alert_markup() -> InlineKeyboardMarkup:
    """Inline keyboard attached to storage warnings & /storage panels."""
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("💾 ʙᴀᴄᴋᴜᴘ & ᴄʟᴇᴀɴ sᴛᴏʀᴀɢᴇ", callback_data="sh_backup_clean")],
            [
                InlineKeyboardButton("🧪 ᴠᴇʀɪғʏ ᴅʙ", callback_data="sh_verify_backup"),
                InlineKeyboardButton("🔄 ʀᴇғʀᴇsʜ", callback_data="sh_storage_stats"),
            ],
            [InlineKeyboardButton("❌ ᴄʟᴏsᴇ", callback_data="close")],
        ]
    )


async def format_storage_report(
    metrics: Optional[Dict[str, Any]] = None,
    *,
    header: str = "💽 <b>ʀᴇᴀʟ ᴄᴏɴᴛᴀɪɴᴇʀ, ᴍᴇᴍᴏʀʏ &amp; ᴅᴀᴛᴀʙᴀsᴇ sᴛᴀᴛᴜs</b>",
) -> str:
    """Render an HTML status card showing exact Total / Used / Free RAM, Disk, MongoDB, and Telegram cache."""
    m = metrics or await asyncio.to_thread(_read_container_metrics)
    app_st = m.get("app_storage") or {}
    folders = app_st.get("folders_mb") or {}

    cached_tracks = 0
    backup_docs = 0
    last_backup_at = 0
    last_zip = "ɴᴏɴᴇ"
    last_bkp_kb = 0.0
    tg_hits = 0
    disk_hits = 0
    uploads = 0
    cache_errs = 0
    last_cache_err = ""
    mongo_st: Dict[str, Any] = {
        "ok": False,
        "data_mb": 0.0,
        "storage_mb": 0.0,
        "index_mb": 0.0,
        "used_mb": 0.0,
        "free_mb": 512.0,
        "quota_mb": 512.0,
        "used_pct": 0.0,
        "collections": 0,
        "objects": 0,
    }

    with contextlib.suppress(Exception):
        from AnnieXMedia.core.track_cache import get_last_cache_error, stats as tc_stats, track_cachedb
        from AnnieXMedia.core.mongo import mongodb, read_mongo_storage_stats

        mongo_st, raw_ct, raw_bk, latest = await asyncio.gather(
            read_mongo_storage_stats(),
            track_cachedb.count_documents({}),
            mongodb.storage_backups.count_documents({}),
            mongodb.storage_backups.find_one({}, sort=[("created_at", -1)]),
        )
        cached_tracks = int(raw_ct or 0)
        backup_docs = int(raw_bk or 0)
        if latest:
            last_backup_at = int(latest.get("created_at") or 0)
            last_zip = str(latest.get("zip_name") or "archive.zip")
            last_bkp_kb = float(latest.get("size_bytes") or 0) / 1024.0
        tg_hits = int(tc_stats.get("tg_hits", 0))
        disk_hits = int(tc_stats.get("disk_hits", 0))
        uploads = int(tc_stats.get("uploads", 0))
        cache_errs = int(tc_stats.get("upload_errors", 0)) + int(tc_stats.get("download_errors", 0))
        last_cache_err = html.escape(get_last_cache_error())

    last_bkp_lbl = (
        f"{time.strftime('%Y-%m-%d %H:%M ᴜᴛᴄ', time.gmtime(last_backup_at))} ({last_bkp_kb:.1f}ᴋʙ)"
        if last_backup_at > 0
        else "ɴᴏɴᴇ ʏᴇᴛ"
    )
    disk_used_gb = float(m.get("disk_used_mb", 0.0)) / 1024.0
    disk_free_gb = float(m.get("disk_free_mb", 0.0)) / 1024.0
    disk_total_gb = float(m.get("disk_total_mb", 0.0)) / 1024.0
    disk_raw_gb = float(m.get("disk_raw_total_mb", m.get("disk_total_mb", 0.0))) / 1024.0
    app_used_mb = float(m.get("app_used_mb", app_st.get("total_mb", 0.0)))
    app_free_mb = float(m.get("app_free_mb", 0.0))
    app_quota_mb = float(m.get("app_quota_mb", 2000.0))
    app_pct = float(m.get("app_pct", 0.0))
    app_label = str(m.get("app_quota_label") or "ᴡᴏʀᴋsᴘᴀᴄᴇ")
    err_note = f"\n• <b>ᴄᴀᴄʜᴇ ᴇʀʀᴏʀs :</b> <code>{cache_errs}</code> (<code>{last_cache_err}</code>)" if (cache_errs or last_cache_err) else ""

    return (
        f"{header}\n\n"
        "🧠 <b>ᴄᴏɴᴛᴀɪɴᴇʀ ʀᴀᴍ &amp; ᴅɪsᴋ (ᴜsᴇᴅ / ғʀᴇᴇ / ᴛᴏᴛᴀʟ)</b>\n"
        f"• <b>ʀᴀᴍ :</b> <code>{float(m['ram_pct']):.1f}%</code> — "
        f"<b>ᴜsᴇᴅ :</b> <code>{float(m['used_mb']):.1f}ᴍʙ</code> | "
        f"<b>ғʀᴇᴇ :</b> <code>{float(m['free_mb']):.1f}ᴍʙ</code> | "
        f"<b>ᴛᴏᴛᴀʟ :</b> <code>{float(m['total_mb']):.0f}ᴍʙ</code> (ʀss : <code>{float(m['rss_mb']):.0f}ᴍʙ</code>)\n"
        f"• <b>ʀᴏᴏᴛ ғɪʟᴇsʏsᴛᴇᴍ (ᴏᴠᴇʀʟᴀʏ) :</b> <code>{float(m['disk_pct']):.1f}%</code> — "
        f"<b>ᴜsᴇᴅ :</b> <code>{disk_used_gb:.2f}ɢʙ</code> | "
        f"<b>ғʀᴇᴇ :</b> <code>{disk_free_gb:.2f}ɢʙ</code> | "
        f"<b>ᴜsᴀʙʟᴇ :</b> <code>{disk_total_gb:.2f}ɢʙ</code> (<code>{disk_raw_gb:.2f}ɢʙ</code> ʀᴀᴡ)\n"
        f"• <b>ᴀᴘᴘ ᴇᴘʜᴇᴍᴇʀᴀʟ ({app_label}) :</b> <code>{app_pct:.1f}%</code> — "
        f"<b>ᴜsᴇᴅ :</b> <code>{app_used_mb:.2f}ᴍʙ</code> | "
        f"<b>ғʀᴇᴇ :</b> <code>{app_free_mb:.2f}ᴍʙ</code> | "
        f"<b>ᴛᴏᴛᴀʟ :</b> <code>{app_quota_mb:.0f}ᴍʙ</code> (<code>{int(app_st.get('total_files', 0))}</code> ғɪʟᴇs)\n"
        f"  └ <i>ᴅᴏᴡɴʟᴏᴀᴅs :</i> <code>{folders.get('downloads', 0.0):.1f}ᴍʙ</code> · "
        f"<i>ᴄᴀᴄʜᴇ :</i> <code>{folders.get('cache', 0.0):.1f}ᴍʙ</code> · "
        f"<i>ʀᴀᴡ/ᴘʟᴀʏ :</i> <code>{folders.get('raw_files', 0.0) + folders.get('playback', 0.0):.1f}ᴍʙ</code> · "
        f"<i>ʟᴏɢs/ʙᴋᴘ :</i> <code>{folders.get('logs', 0.0) + folders.get('backup', 0.0):.1f}ᴍʙ</code>\n\n"
        "🗄️ <b>ᴍᴏɴɢᴏᴅʙ ᴅᴀᴛᴀʙᴀsᴇ (ᴀᴛʟᴀs ʟɪᴠᴇ)</b>\n"
        f"• <b>ᴅʙ ǫᴜᴏᴛᴀ (ᴍ0 512ᴍʙ ʀᴇғ) :</b> <code>{float(mongo_st['used_pct']):.1f}%</code> — "
        f"<b>ᴜsᴇᴅ :</b> <code>{float(mongo_st['used_mb']):.2f}ᴍʙ</code> | "
        f"<b>ғʀᴇᴇ :</b> <code>{float(mongo_st['free_mb']):.2f}ᴍʙ</code> | "
        f"<b>ᴛᴏᴛᴀʟ :</b> <code>{float(mongo_st['quota_mb']):.0f}ᴍʙ</code>\n"
        f"• <b>ʙʀᴇᴀᴋᴅᴏᴡɴ :</b> <i>ᴅᴀᴛᴀ :</i> <code>{float(mongo_st['data_mb']):.2f}ᴍʙ</code> · "
        f"<i>ɪɴᴅᴇx :</i> <code>{float(mongo_st['index_mb']):.2f}ᴍʙ</code> · "
        f"<i>sᴛᴏʀᴀɢᴇ :</i> <code>{float(mongo_st['storage_mb']):.2f}ᴍʙ</code> "
        f"(<code>{mongo_st['collections']}</code> ᴄᴏʟʟs, <code>{mongo_st['objects']}</code> ᴅᴏᴄs)\n\n"
        "☁️ <b>ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ + ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ &amp; ᴄᴀᴄʜᴇ</b>\n"
        f"• <b>ᴄᴀᴄʜᴇᴅ ᴛʀᴀᴄᴋs (sᴜʙ-1s ᴘʟᴀʏ) :</b> <code>{cached_tracks}</code> "
        f"(ᴅɪsᴋ : <code>{disk_hits}</code>, ᴛɢ : <code>{tg_hits}</code>, ᴜᴘʟᴏᴀᴅs : <code>{uploads}</code>)\n"
        f"• <b>ɢʀᴏᴜᴘ ʙᴀᴄᴋᴜᴘs ʟᴏɢɢᴇᴅ :</b> <code>{backup_docs}</code> | <b>ʟᴀsᴛ :</b> <code>{last_bkp_lbl}</code>\n"
        f"• <b>ʟᴀsᴛ ᴀʀᴄʜɪᴠᴇ :</b> <code>{html.escape(last_zip)}</code>{err_note}"
    )


async def _send_to_owner_and_group(
    text: str,
    *,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    notify_group: bool = False,
) -> None:
    from AnnieXMedia import app

    if not getattr(app, "id", 0) or not getattr(app, "is_connected", False):
        return
    targets = []
    if config.OWNER_ID:
        targets.append(int(config.OWNER_ID))
    if (notify_group or not targets) and config.LOGGER_ID and int(config.LOGGER_ID) not in targets:
        targets.append(int(config.LOGGER_ID))
    for tgt in targets:
        try:
            await app.send_message(
                tgt,
                text[:4000],
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
        except Exception as exc:
            log.debug(f"Storage alert delivery skipped for {tgt}: {redact_secrets(str(exc))[:120]}")


async def backup_and_clean_storage(
    reason: str = "auto_90pct",
    trigger_user_id: int = 0,
) -> Dict[str, Any]:
    """Backup all tracks + MongoDB to Telegram Group & MongoDB ledger FIRST, then clean Koyeb disk & RAM."""
    async with _get_storage_clean_lock():
        now = time.time()
        before = await asyncio.to_thread(_read_container_metrics)
        before_app_mb = float((before.get("app_storage") or {}).get("total_mb", 0.0))

        # Step 1: Backup & upload all local uncached media + MongoDB collections to Group + MongoDB FIRST
        backup_res: Dict[str, Any] = {
            "ok": False,
            "collections": 0,
            "offloaded": {"uploaded": 0, "already_cached": 0, "errors": 0},
            "error": "",
        }
        try:
            from AnnieXMedia.plugins.sudo.backup import run_full_backup_to_group

            backup_res = await run_full_backup_to_group(
                reason=reason,
                offload_media=True,
                max_offload_files=16,
            )
        except Exception as exc:
            err_s = redact_secrets(str(exc))[:180]
            backup_res["error"] = err_s
            log.warning(f"Backup step failed before cleanup ({reason}): {err_s}")

        # Step 2: Safely purge all unprotected ephemeral storage AFTER backup completes
        active_ids: set[int] = set()
        with contextlib.suppress(Exception):
            from AnnieXMedia.utils.database import get_active_chats

            active_ids = set(await get_active_chats())

        protected = snapshot_protected_paths()
        preserve_sec = 0 if float(before["disk_pct"]) >= 95.0 else 30
        clean_res = await asyncio.to_thread(
            clean_local_storage,
            protected,
            include_downloads=True,
            max_log_bytes=262144,
            preserve_recent_sec=preserve_sec,
        )

        # Step 3: Release in-memory runtime caches + Python GC + C heap arena
        trimmed = _trim_all_runtime_caches(now, active_ids=active_ids, aggressive=True)
        with contextlib.suppress(Exception):
            from AnnieXMedia.platforms.Youtube import clear_youtube_caches

            await clear_youtube_caches()
        await _release_memory_async()

        after = await asyncio.to_thread(_read_container_metrics)
        health_state["last_ram_pct"] = round(float(after["ram_pct"]), 1)
        health_state["last_free_mb"] = round(float(after["free_mb"]), 1)
        health_state["last_rss_mb"] = round(float(after["rss_mb"]), 1)
        health_state["last_disk_pct"] = round(float(after["disk_pct"]), 1)
        health_state["last_disk_free_mb"] = round(float(after["disk_free_mb"]), 1)
        health_state["last_disk_total_mb"] = round(float(after["disk_total_mb"]), 1)
        after_app_mb = float((after.get("app_storage") or {}).get("total_mb", 0.0))
        health_state["last_app_storage_mb"] = round(after_app_mb, 2)
        health_state["storage_cleanups"] += 1
        if backup_res.get("ok"):
            health_state["storage_backups"] += 1
        health_state["last_storage_cleanup_at"] = int(now)

        freed_app_mb = max(float(clean_res.get("freed_mb", 0.0)), max(0.0, before_app_mb - after_app_mb))
        off = backup_res.get("offloaded") or {}

        log.info(
            f"🧹 Backup & Storage Clean ({reason}): backup_ok={backup_res.get('ok')} "
            f"offloaded={off.get('uploaded', 0)} removed={clean_res.get('removed_files', 0)} "
            f"freed={freed_app_mb:.2f}MB disk={before['disk_pct']:.1f}%->{after['disk_pct']:.1f}% "
            f"ram={before['ram_pct']:.1f}%->{after['ram_pct']:.1f}%"
        )

        # Notify Owner + Group when triggered automatically (or outside inline button edit)
        if reason.startswith("auto") or reason == "manual_cmd":
            bkp_status = (
                f"✅ ᴜᴘʟᴏᴀᴅᴇᴅ ᴛᴏ ɢʀᴏᴜᴘ (<code>{backup_res.get('collections', 0)}</code> ᴅʙ ᴄᴏʟʟᴇᴄᴛɪᴏɴs, "
                f"<code>{off.get('uploaded', 0)}</code> ᴛʀᴀᴄᴋs ᴏғғʟᴏᴀᴅᴇᴅ)"
                if backup_res.get("ok")
                else f"⚠️ ʙᴀᴄᴋᴜᴘ ᴡᴀʀɴɪɴɢ : <code>{html.escape(str(backup_res.get('error') or 'ᴏғғʟɪɴᴇ'))}</code>"
            )
            summary_msg = (
                f"🧹 <b>ᴀᴜᴛᴏᴍᴀᴛɪᴄ sᴛᴏʀᴀɢᴇ ʙᴀᴄᴋᴜᴘ &amp; ᴄʟᴇᴀɴᴜᴘ ᴄᴏᴍᴘʟᴇᴛᴇᴅ</b> (<code>{html.escape(reason)}</code>)\n\n"
                f"• <b>ʙᴀᴄᴋᴜᴘ sᴛᴀᴛᴜs :</b> {bkp_status}\n"
                f"• <b>ʀᴇᴍᴏᴠᴇᴅ ʟᴏᴄᴀʟ ғɪʟᴇs :</b> <code>{clean_res.get('removed_files', 0)}</code> "
                f"(ᴀᴄᴛɪᴠᴇ ᴋᴇᴘᴛ : <code>{clean_res.get('skipped_protected', 0)}</code>, "
                f"ᴀʟʀᴇᴀᴅʏ ᴄᴀᴄʜᴇᴅ : <code>{off.get('already_cached', 0)}</code>)\n"
                f"• <b>ғʀᴇᴇᴅ ᴀᴘᴘ sᴛᴏʀᴀɢᴇ :</b> <code>{freed_app_mb:.2f}ᴍʙ</code> | <b>ʀᴇᴍᴀɪɴɪɴɢ ᴀᴘᴘ :</b> <code>{after_app_mb:.2f}ᴍʙ</code> / <code>{float(after.get('app_quota_mb', after.get('disk_total_mb', 2000.0))):.0f}ᴍʙ</code>\n"
                f"• <b>ᴏᴠᴇʀʟᴀʏ ᴅɪsᴋ :</b> <code>{before['disk_pct']:.1f}%</code> → <code>{after['disk_pct']:.1f}%</code> "
                f"(ᴜsᴇᴅ <code>{after['disk_used_mb']:.0f}ᴍʙ</code> / ғʀᴇᴇ <code>{after['disk_free_mb']:.0f}ᴍʙ</code>)\n"
                f"• <b>ʀᴀᴍ :</b> <code>{before['ram_pct']:.1f}%</code> → <code>{after['ram_pct']:.1f}%</code> "
                f"(ᴜsᴇᴅ <code>{after['used_mb']:.1f}ᴍʙ</code> / ғʀᴇᴇ <code>{after['free_mb']:.1f}ᴍʙ</code> / <code>{after['total_mb']:.0f}ᴍʙ</code>, ʀss : <code>{after['rss_mb']:.0f}ᴍʙ</code>)"
            )
            await _send_to_owner_and_group(
                summary_msg,
                reply_markup=storage_alert_markup(),
                notify_group=True,
            )

        return {
            "ok": True,
            "reason": reason,
            "trigger_user_id": trigger_user_id,
            "backup": backup_res,
            "clean": clean_res,
            "freed_mb": round(freed_app_mb, 2),
            "trimmed_caches": trimmed,
            "before": before,
            "after": after,
        }


async def _run_pressure_cleanup(now: float) -> None:
    """Monitor container disk & RAM; auto-backup+clean at 90% storage and alert Owner with Clean button."""
    global _last_pressure_prune_ts, _last_storage_alert_ts, _last_auto_90_ts, _last_mongo_prune_ts
    from AnnieXMedia.utils.database import is_autostorage

    auto_storage_on = await is_autostorage()

    # Periodically check MongoDB M0 512MB usage (>=80%) -> auto-prune stale (>30d) track_cache metadata
    if auto_storage_on and (now - _last_mongo_prune_ts) >= 3600.0:
        _last_mongo_prune_ts = now
        with contextlib.suppress(Exception):
            from AnnieXMedia.core.mongo import read_mongo_storage_stats
            from AnnieXMedia.core.track_cache import prune_stale_mongo_cache

            ms = await read_mongo_storage_stats()
            if ms.get("ok") and float(ms.get("used_pct", 0.0)) >= 80.0:
                await prune_stale_mongo_cache(max_age_days=30, batch_limit=500)

    m = await asyncio.to_thread(_read_container_metrics)
    ram_pct = float(m["ram_pct"])
    free_mb = float(m["free_mb"])
    rss_mb = float(m["rss_mb"])
    disk_pct = float(m["disk_pct"])
    app_mb = float((m.get("app_storage") or {}).get("total_mb", 0.0))

    health_state["last_ram_pct"] = round(ram_pct, 1)
    health_state["last_free_mb"] = round(free_mb, 1)
    health_state["last_rss_mb"] = round(rss_mb, 1)
    health_state["last_disk_pct"] = round(disk_pct, 1)
    health_state["last_disk_free_mb"] = round(float(m["disk_free_mb"]), 1)
    health_state["last_disk_total_mb"] = round(float(m["disk_total_mb"]), 1)
    health_state["last_app_storage_mb"] = round(app_mb, 2)

    # 1. Critical >= 90% usable disk OR >= 420MB media bloat -> Auto backup to Group/Mongo + clean disk & RAM
    if auto_storage_on and (disk_pct >= _DISK_CRITICAL_PCT or app_mb >= _MEDIA_CRITICAL_MB) and (
        now - _last_auto_90_ts
    ) >= _AUTO_90_COOLDOWN_SEC:
        _last_auto_90_ts = now
        _last_pressure_prune_ts = now
        _last_storage_alert_ts = now
        crit_reason = f"auto_{disk_pct:.0f}pct" if disk_pct >= _DISK_CRITICAL_PCT else f"auto_{app_mb:.0f}mb"
        await backup_and_clean_storage(reason=crit_reason)
        return

    # 2. Moderate/High pressure -> Trim caches, prune media, and alert Owner with "Backup & Clean" button
    warn_storage = disk_pct >= _STORAGE_WARN_PCT or app_mb >= _MEDIA_WARN_MB
    under_pressure = (
        ram_pct >= _RAM_PRESSURE_PCT
        or free_mb <= _MIN_FREE_RAM_MB
        or disk_pct >= _DISK_PRESSURE_PCT
        or warn_storage
    )
    if not under_pressure:
        return

    if (now - _last_storage_alert_ts) >= _STORAGE_ALERT_COOLDOWN_SEC and warn_storage:
        _last_storage_alert_ts = now
        alert_txt = await format_storage_report(
            m,
            header=(
                "⚠️ <b>sᴛᴏʀᴀɢᴇ ᴜsᴀɢᴇ ᴀʟᴇʀᴛ (ᴏᴡɴᴇʀ ᴀᴄᴛɪᴏɴ ᴀᴠᴀɪʟᴀʙʟᴇ)</b>\n"
                f"<i>ᴏᴠᴇʀʟᴀʏ ᴅɪsᴋ ʀᴇᴀᴄʜᴇᴅ <b>{disk_pct:.1f}%</b> (ᴀᴘᴘ ᴇᴘʜᴇᴍᴇʀᴀʟ : <b>{app_mb:.1f}ᴍʙ</b>). "
                f"ᴀᴜᴛᴏ-ʙᴀᴄᴋᴜᴘ &amp; ᴄʟᴇᴀɴ ʀᴜɴs ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ᴀᴛ <b>{_DISK_CRITICAL_PCT:.0f}%</b> ᴅɪsᴋ ᴏʀ <b>{_MEDIA_CRITICAL_MB:.0f}ᴍʙ</b> ᴄᴀᴄʜᴇ.</i>"
            ),
        )
        await _send_to_owner_and_group(
            alert_txt,
            reply_markup=storage_alert_markup(),
            notify_group=False,
        )

    if (now - _last_pressure_prune_ts) < _PRESSURE_CLEAN_SEC:
        return
    _last_pressure_prune_ts = now

    active_ids: set[int] = set()
    with contextlib.suppress(Exception):
        from AnnieXMedia.utils.database import get_active_chats

        active_ids = set(await get_active_chats())

    trimmed = _trim_all_runtime_caches(now, active_ids=active_ids, aggressive=ram_pct >= 90.0)
    protected = snapshot_protected_paths()
    if auto_storage_on:
        with contextlib.suppress(Exception):
            await asyncio.to_thread(prune_storage_cache, 900, 192 * 1024 * 1024, protected)
            await asyncio.to_thread(_prune_runtime_artifacts, now, False, protected)
    await _release_memory_async()

    after_m = await asyncio.to_thread(_read_container_metrics)
    ram_after = float(after_m["ram_pct"])
    free_after = float(after_m["free_mb"])
    rss_after = float(after_m["rss_mb"])
    health_state["last_ram_pct"] = round(ram_after or ram_pct, 1)
    health_state["last_free_mb"] = round(free_after, 1)
    health_state["last_rss_mb"] = round(rss_after, 1)
    health_state["last_disk_pct"] = round(float(after_m["disk_pct"]), 1)
    health_state["last_disk_free_mb"] = round(float(after_m["disk_free_mb"]), 1)
    health_state["last_app_storage_mb"] = round(float((after_m.get("app_storage") or {}).get("total_mb", 0.0)), 2)
    reclaimed_mb = max(0.0, free_after - free_mb)
    health_state["pressure_cleanups"] += 1
    msg = (
        f"⚡ Pressure self-heal reclaimed RAM/disk (RAM={health_state['last_ram_pct']:.1f}%, "
        f"free={free_after:.0f}MB, rss={rss_after:.0f}MB, +{reclaimed_mb:.1f}MB, "
        f"disk={health_state['last_disk_pct']:.1f}%, trimmed={trimmed})."
    )
    if trimmed > 0 or reclaimed_mb >= 2.0:
        log.info(msg)
    else:
        log.debug(msg)


async def _run_git_cmd(*args: str, timeout: float = 25.0, env: Optional[Dict[str, str]] = None) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        "git",
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
            await proc.wait()
        return -1, "", "git command timed out"
    except asyncio.CancelledError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
            await proc.wait()
        raise
    return (
        -1 if proc.returncode is None else int(proc.returncode),
        stdout.decode("utf-8", errors="replace").strip(),
        redact_secrets(stderr.decode("utf-8", errors="replace").strip()),
    )


def _is_runtime_idle(active_ids: list) -> tuple[bool, str]:
    """Verify no VC call, active download, cache upload, broadcast, backup, or cleanup is running."""
    if active_ids:
        return False, "Active voice chats running; update deferred until idle."
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.call import StreamController

        if StreamController.active_calls or any(lk.locked() for lk in list(StreamController._locks.values())):
            return False, "Active call lock in progress; update deferred until idle."
    with contextlib.suppress(Exception):
        from AnnieXMedia.utils.downloader import _inflight

        if _inflight:
            return False, "Media downloads in progress; update deferred until idle."
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.track_cache import _uploading_keys

        if _uploading_keys:
            return False, "Telegram cache uploads in progress; update deferred until idle."
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.misc import broadcast

        if getattr(broadcast, "IS_BROADCASTING", False):
            return False, "Broadcast in progress; update deferred until idle."
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.sudo.backup import _backup_lock

        if _backup_lock.locked():
            return False, "Database backup in progress; update deferred until idle."
    if _storage_clean_lock is not None and _storage_clean_lock.locked():
        return False, "Storage cleanup in progress; update deferred until idle."
    return True, ""


async def _check_and_run_auto_update(
    now: float,
    active_ids: Optional[list] = None,
    force: bool = False,
) -> str:
    """Pull fast-forward upstream commits and cleanly re-exec only when Voice Chats & background jobs are idle."""
    global _last_autoupdate_ts
    from AnnieXMedia.utils.database import get_active_chats, is_autoupdate

    if not force and not await is_autoupdate():
        return "disabled"
    interval = max(300, int(getattr(config, "AUTO_UPDATE_INTERVAL", 3600)))
    if not force and (now - _last_autoupdate_ts) < interval:
        return "cooldown"

    if not os.path.isdir(".git"):
        return "⚠️ No `.git` repository present; skipping git auto-update."

    current_active = active_ids if active_ids is not None else await get_active_chats()
    idle_ok, busy_reason = _is_runtime_idle(current_active)
    if not idle_ok:
        return f"⚠️ {busy_reason}"

    _last_autoupdate_ts = now
    clean_repo = (config.UPSTREAM_REPO or "").strip()
    branch = (config.UPSTREAM_BRANCH or "Master").strip()
    fetch_target = clean_repo or "origin"
    git_env = None
    if config.GIT_TOKEN:
        from AnnieXMedia.core.git import _git_auth_env

        git_env = {**os.environ, **_git_auth_env(config.GIT_TOKEN)}

    rc, _, err = await _run_git_cmd("fetch", fetch_target, branch, timeout=30.0, env=git_env)
    if rc != 0:
        return f"⚠️ Upstream fetch skipped: `{err[:160]}`"

    rc_cnt, out_cnt, _ = await _run_git_cmd("rev-list", "--count", "HEAD..FETCH_HEAD")
    try:
        ahead = int(out_cnt) if rc_cnt == 0 else 0
    except ValueError:
        ahead = 0
    if ahead <= 0:
        return "✅ Already up to date with upstream."

    rc_merge, _, merge_err = await _run_git_cmd("merge", "--ff-only", "FETCH_HEAD")
    if rc_merge != 0:
        return f"⚠️ Fast-forward update skipped (local divergence): `{merge_err[:160]}`"

    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "compileall",
        "-q",
        "AnnieXMedia",
        "strings",
        "config.py",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, comp_err = await asyncio.wait_for(proc.communicate(), timeout=45.0)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
            await proc.wait()
        await _run_git_cmd("reset", "--hard", "ORIG_HEAD")
        return "❌ Aborted update after syntax check timed out."
    except asyncio.CancelledError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
            await proc.wait()
        raise
    if proc.returncode != 0:
        await _run_git_cmd("reset", "--hard", "ORIG_HEAD")
        return f"❌ Aborted update after syntax check failed: `{redact_secrets(comp_err.decode('utf-8', 'replace'))[:160]}`"

    health_state["auto_updates"] += 1
    log.info(f"🔄 Idle Auto-Update applied {ahead} commit(s) from {branch}; restarting cleanly...")
    await _notify_logger(f"🔄 <b>Auto-Update:</b> Pulled <code>{ahead}</code> commit(s) while idle; restarting...")

    protected = snapshot_protected_paths()
    with contextlib.suppress(Exception):
        await asyncio.to_thread(prune_storage_cache, 0, 128 * 1024 * 1024, protected)
    from AnnieXMedia.core.tasks import cancel_all_tasks
    from AnnieXMedia.utils.sys import graceful_shutdown_for_exec

    with contextlib.suppress(Exception):
        await cancel_all_tasks(timeout=3.0)
    await graceful_shutdown_for_exec()
    os.execv(sys.executable, [sys.executable, "-m", "AnnieXMedia"])
    return f"🔄 Applied {ahead} commit(s); restarting..."


async def check_and_run_auto_update_now() -> str:
    """Manual SUDOERS trigger to check and apply idle-safe upstream updates immediately."""
    return await _check_and_run_auto_update(time.time(), force=True)


_last_auto_backup_ts = 0.0
_auto_backup_seeded = False


async def _run_idle_maintenance(now: float) -> None:
    """Trim caches, prune disk, backup Mongo periodically, collect garbage, and check updates while idle."""
    global _last_idle_maint_ts, _last_gc_ts, _last_auto_backup_ts, _auto_backup_seeded
    from AnnieXMedia.utils.database import get_active_chats, is_autobackup, is_autostorage

    active_ids = await get_active_chats()
    if active_ids:
        return
    if (now - _last_idle_maint_ts) < _IDLE_MAINT_SEC:
        return
    _last_idle_maint_ts = now

    if not _auto_backup_seeded:
        _auto_backup_seeded = True
        with contextlib.suppress(Exception):
            from AnnieXMedia.plugins.sudo.backup import storage_backupsdb

            latest = await storage_backupsdb.find_one(
                {}, sort=[("created_at", -1)], projection={"created_at": 1}
            )
            if latest and isinstance(latest.get("created_at"), (int, float)):
                _last_auto_backup_ts = max(_last_auto_backup_ts, float(latest["created_at"]))

    trimmed = _trim_all_runtime_caches(now, active_ids=set())
    protected = snapshot_protected_paths()

    if await is_autostorage():
        with contextlib.suppress(Exception):
            await asyncio.to_thread(_prune_runtime_artifacts, now, True, protected)

    if (now - _last_gc_ts) >= _IDLE_GC_SEC:
        _last_gc_ts = now
        await _release_memory_async()

    health_state["idle_cleanups"] += 1
    health_state["last_idle_cleanup_at"] = int(now)
    if trimmed:
        log.debug(f"🧹 Idle self-heal trimmed {trimmed} stale cache entries.")

    if config.LOGGER_ID and (now - _last_auto_backup_ts) >= 43200.0 and await is_autobackup():
        _last_auto_backup_ts = now
        with contextlib.suppress(Exception):
            await backup_and_clean_storage(reason="auto_schedule")

    with contextlib.suppress(Exception):
        await _check_and_run_auto_update(now, active_ids=active_ids)


async def run_heal_cycle() -> None:
    """Execute one non-blocking self-healing pass across DB, clients, services, calls, cookies, and resources."""
    global _last_prune_ts, _heal_cycle_lock
    if _heal_cycle_lock is None:
        _heal_cycle_lock = asyncio.Lock()
    if _heal_cycle_lock.locked():
        return
    async with _heal_cycle_lock:
        health_state["last_check_at"] = int(time.time())

        if _yielded_session:
            return

        db_ok = True
        try:
            await asyncio.wait_for(_mongo_async_.admin.command("ping"), timeout=6.0)
            was_down = not bool(health_state.get("db_ok", True))
            health_state["db_ok"] = True
            await renew_instance_lease()
            if was_down:
                with contextlib.suppress(Exception):
                    await ensure_indexes()
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core.vc_state import restore_vc_sessions

                    await restore_vc_sessions()
                with contextlib.suppress(Exception):
                    from AnnieXMedia.plugins.Manager.promote import restore_pending_tempadmins

                    await restore_pending_tempadmins()
        except Exception as exc:
            db_ok = False
            health_state["db_ok"] = False
            health_state["last_error"] = redact_secrets(str(exc))[:200]
            log.warning(f"🛡️ MongoDB health check failed: {health_state['last_error']}")

        if _yielded_session:
            return

        steps = [
            ("bot_client", _check_and_heal_bot()),
            ("assistants", _check_and_heal_assistants()),
            ("runtime_services", _check_and_heal_runtime_services()),
            ("cookies_and_caches", _refresh_cookies_and_caches_if_needed()),
        ]
        if db_ok:
            steps.insert(3, ("calls_and_queues", _heal_calls_and_queues()))

        for step_name, coro in steps:
            try:
                await coro
            except Exception as exc:
                log.debug(f"🛡️ Heal step {step_name} warning: {redact_secrets(str(exc))[:160]}")

        now = time.time()
        from AnnieXMedia.utils.database import is_autostorage

        if now - _last_prune_ts >= 600 and await is_autostorage():
            _last_prune_ts = now
            protected = snapshot_protected_paths()
            with contextlib.suppress(Exception):
                await asyncio.to_thread(prune_storage_cache, 10800, 450 * 1024 * 1024, protected)

        maint_steps = [("pressure_cleanup", _run_pressure_cleanup(now))]
        if db_ok:
            from AnnieXMedia.core.party_sync import run_scheduled_parties_tick

            maint_steps.append(("scheduled_parties", run_scheduled_parties_tick()))
            maint_steps.append(("idle_maintenance", _run_idle_maintenance(now)))

        for step_name, coro in maint_steps:
            try:
                await coro
            except Exception as exc:
                log.debug(f"🛡️ Maintenance step {step_name} warning: {redact_secrets(str(exc))[:160]}")


def _ensure_watchdog_and_keepalive() -> None:
    global _watchdog_task, _keepalive_task
    if not _running:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _watchdog_task is None or _watchdog_task.done():
        _watchdog_task = loop.create_task(_watchdog_loop(), name="self-heal-watchdog")
    if _keepalive_task is None or _keepalive_task.done():
        _keepalive_task = loop.create_task(_keep_alive_loop(), name="self-heal-keepalive")
    if _lease_task is None or _lease_task.done():
        start_lease_heartbeat()


async def _watchdog_loop() -> None:
    interval = max(20, int(getattr(config, "SELF_HEAL_INTERVAL", 45)))
    await asyncio.sleep(5)
    while _running:
        try:
            from AnnieXMedia.utils.database import is_autoheal

            if await is_autoheal():
                await run_heal_cycle()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            health_state["last_error"] = redact_secrets(str(exc))[:200]
            log.warning(f"🛡️ Self-heal loop iteration error: {health_state['last_error']}")
        finally:
            if _running and (_keepalive_task is None or _keepalive_task.done() or _lease_task is None or _lease_task.done()):
                _ensure_watchdog_and_keepalive()
                health_state["recoveries"] += 1
        await asyncio.sleep(interval)


async def _keep_alive_loop() -> None:
    interval = max(60, int(getattr(config, "KEEP_ALIVE_INTERVAL", 180)))
    try:
        port = int(os.environ.get("PORT", "8080"))
    except ValueError:
        port = 8080
    local_url = f"http://127.0.0.1:{port}/health"
    public_url = f"{config.WEBAPP_URL}/health" if str(config.WEBAPP_URL).startswith("https://") else ""

    local_failures = 0
    while _running:
        await asyncio.sleep(interval)
        try:
            session = await get_http_session()
            async with session.get(local_url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                ok_local = resp.status == 200
            if ok_local:
                local_failures = 0
            else:
                local_failures += 1
                if local_failures >= 2:
                    from AnnieXMedia.core import server

                    await server.stop_web_server()
                    await server.start_web_server()
                    health_state["recoveries"] += 1
                    local_failures = 0
            if public_url and await is_safe_http_url(public_url):
                with contextlib.suppress(Exception):
                    async with session.get(public_url, timeout=aiohttp.ClientTimeout(total=10)):
                        pass
            health_state["last_keepalive_ok"] = ok_local
            health_state["last_keepalive_at"] = int(time.time())
        except asyncio.CancelledError:
            raise
        except Exception:
            health_state["last_keepalive_ok"] = False
            local_failures += 1
            if local_failures >= 2:
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core import server

                    await server.stop_web_server()
                    await server.start_web_server()
                    health_state["recoveries"] += 1
                    local_failures = 0
        finally:
            if _running and (_watchdog_task is None or _watchdog_task.done() or _lease_task is None or _lease_task.done()):
                _ensure_watchdog_and_keepalive()
                health_state["recoveries"] += 1


def start_self_heal() -> None:
    """Start mutually supervised watchdog & keep-alive tasks and loop exception guard."""
    global _running
    _running = True
    loop = asyncio.get_running_loop()
    install_loop_exception_handler(loop)
    _ensure_watchdog_and_keepalive()
    start_lease_heartbeat()
    log.info("🛡️ Self-Healing Watchdog & Keep-Alive Engine started.")


async def stop_self_heal() -> None:
    global _running, _watchdog_task, _keepalive_task
    _running = False
    cur = asyncio.current_task()
    await stop_lease_heartbeat()
    for t in (_watchdog_task, _keepalive_task):
        if t is not None and t is not cur and not t.done():
            t.cancel()
    for t in (_watchdog_task, _keepalive_task):
        if t is not None and t is not cur:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t
    _watchdog_task = None
    _keepalive_task = None
