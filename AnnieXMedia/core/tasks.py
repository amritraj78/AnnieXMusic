# Authored By Certified Coders © 2025
import asyncio
from typing import Coroutine, Optional, Any

from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.logging import LOGGER

_log = LOGGER(__name__)
_bg_tasks: set[asyncio.Task] = set()


def _extract_chat_id(task_name: str) -> Optional[int]:
    if not task_name:
        return None
    tail = task_name.rsplit("_", 1)[-1]
    if tail.lstrip("-").isdigit():
        try:
            return int(tail)
        except ValueError:
            return None
    return None


def _on_task_done(task: asyncio.Task) -> None:
    _bg_tasks.discard(task)
    if task.cancelled():
        return
    try:
        exc = task.exception()
    except asyncio.CancelledError:
        return
    if exc is None:
        return
    tname = task.get_name()
    clean_err = redact_secrets(f"{type(exc).__name__}: {exc}")[:240]
    _log.warning(f"Background task {tname} failed: {clean_err}")
    try:
        from AnnieXMedia.core.self_heal import report_and_heal_error

        report_and_heal_error(exc, source=f"task:{tname}", chat_id=_extract_chat_id(tname))
    except Exception:
        pass


def spawn_task(
    coro: Coroutine[Any, Any, Any],
    *,
    name: Optional[str] = None,
) -> asyncio.Task:
    """Schedule a background asyncio task with strong reference retention and safe error logging."""
    loop = asyncio.get_running_loop()
    task = loop.create_task(coro, name=name) if name else loop.create_task(coro)
    _bg_tasks.add(task)
    task.add_done_callback(_on_task_done)
    return task


def active_task_count() -> int:
    """Return the number of tracked background tasks currently alive."""
    return len(_bg_tasks)


async def cancel_all_tasks(timeout: float = 4.0) -> None:
    """Cancel and drain active tracked background tasks cleanly during shutdown."""
    pending = [t for t in list(_bg_tasks) if not t.done()]
    for t in pending:
        t.cancel()
    if pending:
        try:
            await asyncio.wait_for(asyncio.gather(*pending, return_exceptions=True), timeout=timeout)
        except Exception:
            pass
    for t in list(_bg_tasks):
        if t.done():
            _bg_tasks.discard(t)
    try:
        from AnnieXMedia.core.track_cache import cancel_bg_tasks

        await cancel_bg_tasks(timeout=2.0)
    except Exception:
        pass
