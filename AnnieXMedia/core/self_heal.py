# Authored By Certified Coders © 2025
"""Self-healing watchdog, idle optimization, error auto-recovery, and keep-alive persistence engine."""
import asyncio
import contextlib
import ctypes
import gc
import os
import signal
import sys
import time
import uuid
from collections import deque
from typing import Any, Dict, Optional

import aiohttp

import config
from AnnieXMedia.core.dir import prune_storage_cache
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.core.mongo import _mongo_async_
from AnnieXMedia.core.security import is_safe_http_url, redact_secrets
from AnnieXMedia.logging import LOGGER

log = LOGGER(__name__)

_START_TS = time.time()
_MAX_BOT_DOWN_STREAK = 6
_STALL_OVERTIME_SEC = 45.0
_GHOST_CONFIRM_TICKS = 2
_ALERT_COOLDOWN_SEC = 300.0
_COOKIE_REFRESH_SEC = 21600.0
_COOKIE_ERR_COOLDOWN = 900.0
_IDLE_MAINT_SEC = 300.0
_IDLE_GC_SEC = 600.0
_PRESSURE_CLEAN_SEC = 180.0
_RAM_PRESSURE_PCT = 84.0
_MIN_FREE_RAM_MB = 64.0
_DISK_PRESSURE_PCT = 82.0
_MAX_CACHE_KEYS = 4096
_ERROR_HEAL_COOLDOWN_SEC = 15.0
_RECONNECT_COOLDOWN_SEC = 20.0
_MAX_DEBUG_LOG_BYTES = 5 * 1024 * 1024

_bot_down_streak = 0
_last_alert_ts = 0.0
_last_cookie_refresh_ts = 0.0
_last_prune_ts = 0.0
_last_idle_maint_ts = 0.0
_last_gc_ts = 0.0
_last_pressure_prune_ts = 0.0
_last_autoupdate_ts = 0.0
_last_reconnect_heal_ts = 0.0
_download_failures = 0

_ghost_ticks: Dict[int, int] = {}
_leaked_call_ticks: Dict[int, int] = {}
_overtime_since: Dict[int, tuple[int, float]] = {}
_error_heal_cooldowns: Dict[str, float] = {}
_revoked_assistants: set[int] = set()
_reported_exc_ids: deque[int] = deque(maxlen=64)
_heal_cycle_lock: Optional[asyncio.Lock] = None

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

        ub_slots = (_ub.one, _ub.two, _ub.three, _ub.four, _ub.five)
        health_state["assistants_online"] = sum(
            1
            for s_idx, ub in enumerate(ub_slots, 1)
            if ub is not None and s_idx not in _revoked_assistants and getattr(ub, "is_connected", False)
        )

    slot_label = f"Assistant {idx}" if idx else "Assistant"
    log.error(f"🚨 {slot_label} session invalidated permanently ({err_txt}). Halting retries.")
    if not already_marked:
        alert = (
            f"🚨 <b>{slot_label} Session Expired / Revoked</b>\n\n"
            f"<code>{err_txt}</code>\n\n"
            "Please generate a fresh <code>STRING_SESSION</code> and update your environment variables."
        )
        for target in (config.LOGGER_ID, config.OWNER_ID):
            if target and getattr(app, "id", 0) and getattr(app, "is_connected", False):
                with contextlib.suppress(Exception):
                    await app.send_message(target, alert)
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
        "auto_updates": int(health_state["auto_updates"]),
        "last_ram_pct": float(health_state["last_ram_pct"]),
        "last_free_mb": float(health_state["last_free_mb"]),
        "last_rss_mb": float(health_state["last_rss_mb"]),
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
            await app.send_message(config.LOGGER_ID, msg[:3800])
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


async def _auto_resolve_error(exc: BaseException, source: str, chat_id: Optional[int]) -> None:
    """Classify runtime exceptions and execute automatic self-healing actions."""
    global _last_reconnect_heal_ts, _download_failures
    err_name = type(exc).__name__
    err_low = str(exc).lower()
    cid = chat_id if isinstance(chat_id, int) and chat_id < 0 else None

    try:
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

        # 1. Stale Voice Chat / missing group call session -> clear call + queue cleanly
        if err_name in ("NoActiveGroupCall", "ConnectionNotFound", "GroupCallNotFoundError", "NotInCallError") or (
            "group call" in err_low and ("not found" in err_low or "inactive" in err_low)
        ):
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
                if hasattr(udb, "links") and isinstance(udb.links, dict):
                    udb.links.pop(cid, None)
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core import assistant_helper

                    assistant_helper._invite_links.pop(cid, None)
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core import webapp_api

                    for k in [k for k in webapp_api._CHAT_ACCESS_CACHE if k[0] == cid]:
                        webapp_api._CHAT_ACCESS_CACHE.pop(k, None)
                health_state["auto_healed_errors"] += 1
                health_state["recoveries"] += 1
                log.info(f"🩹 Auto-cleared stale peer/assistant cache for chat {cid}")
            return

        # 3. YouTube/media extraction failures -> note failure and refresh caches/cookies on threshold
        is_dl_src = any(tok in str(source or "").lower() for tok in ("download", "youtube", "yt", "stream", "call"))
        is_yt_auth_err = (
            "sign in" in err_low
            or "not a bot" in err_low
            or "confirm you" in err_low
            or "cookies" in err_low
            or ("http error 403" in err_low)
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

        # 4. MongoDB transient disconnection -> verify connection & indexes
        if err_name in ("AutoReconnect", "ServerSelectionTimeoutError", "NetworkTimeout", "ConnectionFailure") or (
            "mongodb" in err_low or "serverselection" in err_low
        ):
            if _should_attempt_error_heal("mongo_reconnect", cooldown=20.0):
                try:
                    await asyncio.wait_for(_mongo_async_.admin.command("ping"), timeout=6.0)
                    health_state["db_ok"] = True
                    health_state["auto_healed_errors"] += 1
                    health_state["recoveries"] += 1
                    log.info("🩹 Auto-healed MongoDB connection health probe.")
                except Exception:
                    health_state["db_ok"] = False
            return

        # 5. Disconnected Telegram client / socket timeouts -> reconnect bot & assistants early
        if (
            isinstance(exc, (ConnectionError, TimeoutError, asyncio.TimeoutError, BrokenPipeError))
            or err_name in ("ConnectionNotFound", "TelegramServerError")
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
        eid = id(exc)
        if eid in _reported_exc_ids:
            return
        _reported_exc_ids.append(eid)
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
    from AnnieXMedia import app

    try:
        if not getattr(app, "is_connected", False):
            log.warning("🛡️ Bot client disconnected; attempting reconnect...")
            with contextlib.suppress(Exception):
                await asyncio.wait_for(app.disconnect(), timeout=4.0)
            await asyncio.wait_for(app.connect(), timeout=12.0)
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
    except Exception as exc:
        _bot_down_streak += 1
        health_state["bot_connected"] = False
        health_state["last_error"] = redact_secrets(str(exc))[:240]
        log.warning(f"🛡️ Bot health probe failed ({_bot_down_streak}/{_MAX_BOT_DOWN_STREAK}): {health_state['last_error']}")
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
    global _yielded_session, _yield_lock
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

        for step in (StreamController.stop, userbot.stop, app.stop):
            with contextlib.suppress(Exception):
                await asyncio.wait_for(step(), timeout=6.0)
        if settle_sec > 0:
            await asyncio.sleep(settle_sec)
        await release_instance_lease()
        log.info("🤝 Telegram session released cleanly; waiting for container termination.")


async def acquire_instance_lease(max_wait_sec: float = _LEASE_WAIT_SEC) -> None:
    """Signal any active instance to step down and wait until the shared Telegram lease is free."""
    global _yielded_session
    _yielded_session = False
    col = _mongo_async_.Annie.runtime_locks
    deadline = time.monotonic() + max(0.0, float(max_wait_sec))
    wait_logged = False
    handover_sent_to = ""

    while True:
        now = time.time()
        try:
            doc = await asyncio.wait_for(col.find_one({"_id": _LEASE_DOC_ID}), timeout=4.0)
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
            break
        await asyncio.sleep(1.0)

    claim = {
        "owner": _INSTANCE_ID,
        "updated_at": time.time(),
        "handover_to": "",
        "handover_at": 0.0,
    }
    with contextlib.suppress(Exception):
        await asyncio.wait_for(
            col.update_one({"_id": _LEASE_DOC_ID}, {"$set": claim}, upsert=True),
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
            return False
        await asyncio.wait_for(
            col.update_one(
                {"_id": _LEASE_DOC_ID, "owner": _INSTANCE_ID},
                {"$set": {"updated_at": time.time()}},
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
            if not getattr(ub, "is_connected", False):
                log.warning(f"🛡️ Assistant {idx} disconnected; reconnecting...")
                if not getattr(ub, "is_initialized", None):
                    await asyncio.wait_for(ub.start(), timeout=30.0)
                else:
                    try:
                        await asyncio.wait_for(ub.connect(), timeout=15.0)
                    except Exception:
                        with contextlib.suppress(Exception):
                            await asyncio.wait_for(ub.disconnect(), timeout=5.0)
                        await asyncio.wait_for(ub.start(), timeout=30.0)
                if not getattr(ub, "id", None):
                    me = await asyncio.wait_for(ub.get_me(), timeout=10.0)
                    ub.id, ub.name, ub.username = me.id, me.first_name, me.username
                    if idx not in userbot_mod.assistants:
                        userbot_mod.assistants.append(idx)
                    if me.id not in userbot_mod.assistantids:
                        userbot_mod.assistantids.append(me.id)
                if pt is not None:
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(pt.start(), timeout=15.0)
                health_state["recoveries"] += 1
            online += 1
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

    # 1. Clean ghost active chats that have no queue and no active PyTgCalls session
    for cid in list(active_ids):
        has_q = bool(db.get(cid))
        in_calls = cid in StreamController.active_calls
        if not has_q and not in_calls:
            _ghost_ticks[cid] = _ghost_ticks.get(cid, 0) + 1
            if _ghost_ticks[cid] >= _GHOST_CONFIRM_TICKS:
                _ghost_ticks.pop(cid, None)
                with contextlib.suppress(Exception):
                    await _clear_(cid)
                    health_state["ghost_calls_healed"] += 1
                    health_state["recoveries"] += 1
                    log.info(f"🛡️ Cleared ghost active call state for chat {cid}")
        else:
            _ghost_ticks.pop(cid, None)

    # 1b. Release leaked PyTgCalls sessions where queue is empty but active_calls still holds chat_id
    for cid in list(StreamController.active_calls):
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

        # Never flag a freshly started track as stalled before its actual playback window elapses
        from AnnieXMedia.core.call import get_audio_settings

        spd = float(playing[0].get("speed") or get_audio_settings(cid).get("speed") or 1.0)
        eff_dur = int(dur / max(0.5, min(2.0, spd))) if dur > 0 else 0
        if started_at > 0 and (now - started_at) < max(eff_dur, 10):
            _overtime_since.pop(cid, None)
            continue

        if eff_dur > 0 and played >= eff_dur:
            track_tok = id(playing[0])
            prev_obs = _overtime_since.get(cid)
            if prev_obs is None or prev_obs[0] != track_tok:
                _overtime_since[cid] = (track_tok, now)
                continue
            since = prev_obs[1]
            if now - since >= _STALL_OVERTIME_SEC:
                _overtime_since.pop(cid, None)
                if StreamController._lock_for(cid).locked():
                    continue
                try:
                    assistant = await group_assistant(StreamController, cid)
                    if assistant is None:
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
    for cid in list(db.keys()):
        if cid not in active_ids and db.get(cid) == []:
            db.pop(cid, None)


async def _refresh_cookies_and_caches_if_needed() -> None:
    global _last_cookie_refresh_ts, _download_failures
    now = time.time()
    due_errors = _download_failures >= 3 and (now - _last_cookie_refresh_ts) >= _COOKIE_ERR_COOLDOWN
    due_periodic = bool(config.COOKIE_URL) and (now - _last_cookie_refresh_ts) >= _COOKIE_REFRESH_SEC

    if due_errors:
        _download_failures = 0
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
        _last_cookie_refresh_ts = now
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


def _trim_dict_to(d: dict, limit: int = _MAX_CACHE_KEYS) -> int:
    trimmed = 0
    while len(d) > limit:
        d.pop(next(iter(d)), None)
        trimmed += 1
    return trimmed


def _prune_runtime_artifacts(now: float, prune_media: bool = True) -> None:
    """Truncate oversized error log and remove stale temp artifacts in cache."""
    if prune_media:
        prune_storage_cache()
    err_log = "ignored_errors.log"
    try:
        if os.path.isfile(err_log) and os.path.getsize(err_log) > _MAX_DEBUG_LOG_BYTES:
            with open(err_log, "w", encoding="utf-8"):
                pass
    except OSError:
        pass
    if os.path.isdir("cache"):
        for entry in os.scandir("cache"):
            if entry.is_file() and entry.name.endswith((".txt", ".ogg", ".wav")):
                try:
                    if (now - entry.stat().st_mtime) > 3600:
                        os.remove(entry.path)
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


def _read_container_metrics() -> Dict[str, float]:
    """Return container-aware RAM, free MB, process RSS MB, and disk usage using stdlib probes."""
    ram_pct = 0.0
    used_mb = 0.0
    total_mb = 512.0
    free_mb = 512.0
    rss_mb = _read_rss_mb()
    disk_pct = 0.0

    # Prefer container cgroup limits on PaaS (Koyeb/Docker) when finite
    try:
        for cur_path, max_path in (
            ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory.max"),
            ("/sys/fs/cgroup/memory/memory.usage_in_bytes", "/sys/fs/cgroup/memory/memory.limit_in_bytes"),
        ):
            if os.path.isfile(cur_path) and os.path.isfile(max_path):
                with open(cur_path, encoding="utf-8") as cf, open(max_path, encoding="utf-8") as mf:
                    cur_raw = cf.read().strip()
                    max_raw = mf.read().strip()
                if cur_raw.isdigit() and max_raw.isdigit():
                    cur_b = int(cur_raw)
                    max_b = int(max_raw)
                    if 0 < max_b < (1 << 50):
                        ram_pct = min(100.0, (cur_b / max_b) * 100.0)
                        used_mb = cur_b / (1024 * 1024)
                        total_mb = max_b / (1024 * 1024)
                        free_mb = max(0.0, (max_b - cur_b) / (1024 * 1024))
                        break
    except OSError:
        pass

    if ram_pct == 0.0:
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
                ram_pct = (used_kb / total_kb) * 100.0
                used_mb = used_kb / 1024.0
                total_mb = total_kb / 1024.0
                free_mb = avail_kb / 1024.0
        except OSError:
            pass

    try:
        st = os.statvfs(".")
        if st.f_blocks > 0:
            used_blocks = st.f_blocks - st.f_bavail
            disk_pct = (used_blocks / st.f_blocks) * 100.0
    except OSError:
        pass

    return {
        "ram_pct": ram_pct,
        "used_mb": used_mb,
        "total_mb": total_mb,
        "free_mb": free_mb,
        "rss_mb": rss_mb,
        "disk_pct": disk_pct,
    }


def _read_system_pressure() -> tuple[float, float, float]:
    """Return (ram_used_pct, free_ram_mb, disk_used_pct) using container-aware stdlib probes."""
    m = _read_container_metrics()
    return m["ram_pct"], m["free_mb"], m["disk_pct"]


def _trim_all_runtime_caches(now: float) -> int:
    """Bounded cleanup across in-memory DB mirrors, locks, and game/lyrics caches."""
    from AnnieXMedia.utils import database as udb

    trimmed = 0
    for d_name in (
        "assistantdict",
        "autoend",
        "autoplay",
        "mode_247",
        "count",
        "channelconnect",
        "langm",
        "loop",
        "links",
        "nonadmin",
        "pause",
        "playmode",
        "playtype",
        "skipmode",
        "mute",
    ):
        obj = getattr(udb, d_name, None)
        if isinstance(obj, dict):
            trimmed += _trim_dict_to(obj)

    for cfg_d, lim in ((config.adminlist, 2048), (config.lyrical, 2048), (config.confirmer, 1024)):
        if isinstance(cfg_d, dict):
            trimmed += _trim_dict_to(cfg_d, lim)

    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.admins.callback import checker, voter

        trimmed += _trim_dict_to(checker, 1024) + _trim_dict_to(voter, 1024)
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

        trimmed += _trim_dict_to(vc_state._last_save_ts, 1024)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.call import StreamController

        for k in list(StreamController._locks.keys()):
            if k not in StreamController.active_calls and not StreamController._locks[k].locked():
                StreamController._locks.pop(k, None)
                trimmed += 1
        trimmed += _trim_dict_to(StreamController._last_transition_ts, 1024)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.webapp_api import _LYRICS_CACHE, _RATE_BUCKETS

        for k in list(_LYRICS_CACHE.keys()):
            if (now - _LYRICS_CACHE[k][0]) >= 3600:
                _LYRICS_CACHE.pop(k, None)
                trimmed += 1
        trimmed += _trim_dict_to(_RATE_BUCKETS, 1024)
    with contextlib.suppress(Exception):
        from AnnieXMedia.utils.decorators import play as play_dec

        trimmed += _trim_dict_to(play_dec.links, 1024)
        trimmed += _trim_dict_to(play_dec._play_cooldown, 1024)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core import assistant_helper, prefetch, webapp_api
        from AnnieXMedia.core.call import StreamController, chat_audio_fx

        for d_ref in (
            chat_audio_fx,
            assistant_helper._invite_links,
            webapp_api._CHAT_ACCESS_CACHE,
            webapp_api._PLAY_LOCKS,
            prefetch._recent_vidids,
            prefetch._recent_titles,
            prefetch._last_tracks,
            prefetch._autoplay_locks,
            StreamController._fail_streaks,
        ):
            if isinstance(d_ref, dict):
                trimmed += _trim_dict_to(d_ref, 1024)
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.misc import tts
        from AnnieXMedia.plugins.tools import couples, imposter

        trimmed += _trim_dict_to(tts._voice_sessions, 1024)
        trimmed += _trim_dict_to(imposter._pretender_cache, 1024)
        for k in [k for k, lk in couples._COUPLE_LOCKS.items() if not lk.locked()][:256]:
            if len(couples._COUPLE_LOCKS) > 512:
                couples._COUPLE_LOCKS.pop(k, None)
                trimmed += 1
    return trimmed


_LIBC_HANDLE = None


def _release_os_memory() -> None:
    """Run Python cyclic GC and ask glibc to return unused heap arenas back to Linux."""
    global _LIBC_HANDLE
    with contextlib.suppress(Exception):
        gc.collect()
    try:
        if _LIBC_HANDLE is None and sys.platform.startswith("linux"):
            _LIBC_HANDLE = ctypes.CDLL("libc.so.6")
        if _LIBC_HANDLE is not None and hasattr(_LIBC_HANDLE, "malloc_trim"):
            _LIBC_HANDLE.malloc_trim(0)
    except Exception:
        pass


async def _run_pressure_cleanup(now: float) -> None:
    """Proactively free RAM and prune stale cache files whenever resource pressure spikes."""
    global _last_pressure_prune_ts
    ram_pct, free_mb, disk_pct = await asyncio.to_thread(_read_system_pressure)
    health_state["last_ram_pct"] = round(ram_pct, 1)
    health_state["last_free_mb"] = round(free_mb, 1)
    health_state["last_rss_mb"] = round(await asyncio.to_thread(_read_rss_mb), 1)

    under_pressure = (
        ram_pct >= _RAM_PRESSURE_PCT
        or free_mb <= _MIN_FREE_RAM_MB
        or disk_pct >= _DISK_PRESSURE_PCT
    )
    if not under_pressure or (now - _last_pressure_prune_ts) < _PRESSURE_CLEAN_SEC:
        return
    _last_pressure_prune_ts = now

    trimmed = _trim_all_runtime_caches(now)
    with contextlib.suppress(Exception):
        await asyncio.to_thread(prune_storage_cache, 900)
        await asyncio.to_thread(_prune_runtime_artifacts, now, False)
        await asyncio.to_thread(_release_os_memory)

    ram_after, free_after, _ = await asyncio.to_thread(_read_system_pressure)
    health_state["last_ram_pct"] = round(ram_after or ram_pct, 1)
    health_state["last_free_mb"] = round(free_after, 1)
    health_state["last_rss_mb"] = round(await asyncio.to_thread(_read_rss_mb), 1)
    reclaimed_mb = max(0.0, free_after - free_mb)
    health_state["pressure_cleanups"] += 1
    msg = (
        f"⚡ Pressure self-heal reclaimed RAM/disk (RAM={health_state['last_ram_pct']:.1f}%, "
        f"free={free_after:.0f}MB, rss={health_state['last_rss_mb']:.0f}MB, +{reclaimed_mb:.1f}MB, "
        f"disk={disk_pct:.1f}%, trimmed={trimmed})."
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
    return (
        -1 if proc.returncode is None else int(proc.returncode),
        stdout.decode("utf-8", errors="replace").strip(),
        redact_secrets(stderr.decode("utf-8", errors="replace").strip()),
    )


async def _check_and_run_auto_update(
    now: float,
    active_ids: Optional[list] = None,
    force: bool = False,
) -> str:
    """Pull fast-forward upstream commits and cleanly re-exec only when Voice Chats are idle."""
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
    if current_active:
        return "⚠️ Active voice chats running; update deferred until idle."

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
    if proc.returncode != 0:
        await _run_git_cmd("reset", "--hard", "ORIG_HEAD")
        return f"❌ Aborted update after syntax check failed: `{redact_secrets(comp_err.decode('utf-8', 'replace'))[:160]}`"

    health_state["auto_updates"] += 1
    log.info(f"🔄 Idle Auto-Update applied {ahead} commit(s) from {branch}; restarting cleanly...")
    await _notify_logger(f"🔄 <b>Auto-Update:</b> Pulled <code>{ahead}</code> commit(s) while idle; restarting...")

    with contextlib.suppress(Exception):
        await asyncio.to_thread(prune_storage_cache, 0)
    from AnnieXMedia.utils.sys import graceful_shutdown_for_exec

    await graceful_shutdown_for_exec()
    os.execv(sys.executable, [sys.executable, "-m", "AnnieXMedia"])
    return f"🔄 Applied {ahead} commit(s); restarting..."


async def check_and_run_auto_update_now() -> str:
    """Manual SUDOERS trigger to check and apply idle-safe upstream updates immediately."""
    return await _check_and_run_auto_update(time.time(), force=True)


async def _run_idle_maintenance(now: float) -> None:
    """Trim caches, prune disk, collect garbage, and check updates automatically while Voice Chats are idle."""
    global _last_idle_maint_ts, _last_gc_ts
    from AnnieXMedia.utils.database import get_active_chats

    active_ids = await get_active_chats()
    if active_ids:
        return
    if (now - _last_idle_maint_ts) < _IDLE_MAINT_SEC:
        return
    _last_idle_maint_ts = now

    trimmed = _trim_all_runtime_caches(now)

    with contextlib.suppress(Exception):
        await asyncio.to_thread(_prune_runtime_artifacts, now)

    if (now - _last_gc_ts) >= _IDLE_GC_SEC:
        _last_gc_ts = now
        with contextlib.suppress(Exception):
            await asyncio.to_thread(_release_os_memory)

    health_state["idle_cleanups"] += 1
    health_state["last_idle_cleanup_at"] = int(now)
    if trimmed:
        log.debug(f"🧹 Idle self-heal trimmed {trimmed} stale cache entries.")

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

        try:
            await asyncio.wait_for(_mongo_async_.admin.command("ping"), timeout=6.0)
            health_state["db_ok"] = True
            await renew_instance_lease()
        except Exception as exc:
            health_state["db_ok"] = False
            health_state["last_error"] = redact_secrets(str(exc))[:200]
            log.warning(f"🛡️ MongoDB health check failed: {health_state['last_error']}")

        if _yielded_session:
            return

        await _check_and_heal_bot()
        await _check_and_heal_assistants()
        for step_name, coro in (
            ("runtime_services", _check_and_heal_runtime_services()),
            ("calls_and_queues", _heal_calls_and_queues()),
            ("cookies_and_caches", _refresh_cookies_and_caches_if_needed()),
        ):
            try:
                await coro
            except Exception as exc:
                log.debug(f"🛡️ Heal step {step_name} warning: {redact_secrets(str(exc))[:160]}")

        now = time.time()
        if now - _last_prune_ts >= 600:
            _last_prune_ts = now
            with contextlib.suppress(Exception):
                await asyncio.to_thread(prune_storage_cache)

        for step_name, coro in (
            ("pressure_cleanup", _run_pressure_cleanup(now)),
            ("idle_maintenance", _run_idle_maintenance(now)),
        ):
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


async def _watchdog_loop() -> None:
    interval = max(20, int(getattr(config, "SELF_HEAL_INTERVAL", 45)))
    await asyncio.sleep(5)
    while _running:
        try:
            await run_heal_cycle()
            if _keepalive_task is None or _keepalive_task.done():
                _ensure_watchdog_and_keepalive()
                health_state["recoveries"] += 1
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            health_state["last_error"] = redact_secrets(str(exc))[:200]
            log.warning(f"🛡️ Self-heal loop iteration error: {health_state['last_error']}")
        await asyncio.sleep(interval)


async def _keep_alive_loop() -> None:
    interval = max(60, int(getattr(config, "KEEP_ALIVE_INTERVAL", 180)))
    try:
        port = int(os.environ.get("PORT", "8080"))
    except ValueError:
        port = 8080
    local_url = f"http://127.0.0.1:{port}/health"
    public_url = f"{config.WEBAPP_URL}/health" if str(config.WEBAPP_URL).startswith("https://") else ""

    while _running:
        await asyncio.sleep(interval)
        try:
            session = await get_http_session()
            async with session.get(local_url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                ok_local = resp.status == 200
            if not ok_local:
                from AnnieXMedia.core import server

                await server.start_web_server()
                health_state["recoveries"] += 1
            if public_url and await is_safe_http_url(public_url):
                with contextlib.suppress(Exception):
                    async with session.get(public_url, timeout=aiohttp.ClientTimeout(total=10)):
                        pass
            health_state["last_keepalive_ok"] = ok_local
            health_state["last_keepalive_at"] = int(time.time())
            if _watchdog_task is None or _watchdog_task.done():
                _ensure_watchdog_and_keepalive()
                health_state["recoveries"] += 1
        except asyncio.CancelledError:
            raise
        except Exception:
            health_state["last_keepalive_ok"] = False
            with contextlib.suppress(Exception):
                from AnnieXMedia.core import server

                if server._server is None or not server._server.is_serving():
                    await server.start_web_server()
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
