# Authored By Certified Coders © 2025
import asyncio

from typing import Optional

from AnnieXMedia.core.prefetch import schedule_prefetch_next
from AnnieXMedia.core.self_heal import report_and_heal_error
from AnnieXMedia.core.vc_state import check_sleep_timers, schedule_snapshot_save
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import get_active_chats, is_music_playing

_timer_task: Optional[asyncio.Task] = None


async def timer():
    while True:
        await asyncio.sleep(1)
        try:
            check_sleep_timers()
            active_chats = await get_active_chats()
            for chat_id in active_chats:
                try:
                    if not await is_music_playing(chat_id):
                        continue
                    playing = db.get(chat_id)
                    if not playing or not isinstance(playing, list) or not isinstance(playing[0], dict):
                        continue
                    duration = int(playing[0].get("seconds") or 0)
                    if duration <= 0:
                        continue
                    cur_played = int(playing[0].get("played") or 0)
                    if cur_played >= duration:
                        continue
                    last_written = playing[0].get("_seeker_last_int")
                    if last_written is not None and cur_played != last_written:
                        cur_f = float(cur_played)
                    else:
                        cur_f = float(playing[0].get("_played_f", cur_played))
                    try:
                        spd = max(0.5, min(2.0, float(playing[0].get("speed") or 1.0)))
                    except (TypeError, ValueError):
                        spd = 1.0
                    next_f = min(float(duration), cur_f + spd)
                    played = int(next_f)
                    playing[0]["_played_f"] = next_f
                    playing[0]["_seeker_last_int"] = played
                    playing[0]["played"] = played
                    remaining = duration - played
                    if 0 < remaining <= 22 and len(playing) >= 2:
                        schedule_prefetch_next(chat_id)
                    schedule_snapshot_save(chat_id)
                except (ValueError, TypeError):
                    continue
                except Exception as exc:
                    report_and_heal_error(exc, source="seeker.timer_chat", chat_id=chat_id)
                    continue
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            report_and_heal_error(exc, source="seeker.timer")
            continue


def ensure_timer_running() -> bool:
    """Start or restart the playback seeker task if not alive. Return True if started."""
    global _timer_task
    if _timer_task is not None and not _timer_task.done():
        return False
    try:
        _timer_task = asyncio.get_running_loop().create_task(timer(), name="seeker-timer")
        return True
    except RuntimeError:
        return False


ensure_timer_running()
