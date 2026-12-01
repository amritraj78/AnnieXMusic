# Authored By Certified Coders © 2025
import asyncio
from typing import Union

from AnnieXMedia.misc import db
from AnnieXMedia.utils.formatters import check_duration, seconds_to_min
from config import autoclean, time_to_seconds


async def put_queue(
    chat_id,
    original_chat_id,
    file,
    title,
    duration,
    user,
    vidid,
    user_id,
    stream,
    forceplay: Union[bool, str] = None,
):
    title = title.title()
    try:
        duration_in_seconds = max(time_to_seconds(duration) - 3, 0)
    except Exception:
        duration_in_seconds = 0
    put = {
        "title": title,
        "dur": duration,
        "streamtype": stream,
        "by": user,
        "user_id": user_id,
        "chat_id": original_chat_id,
        "file": file,
        "vidid": vidid,
        "seconds": duration_in_seconds,
        "played": 0,
    }
    if forceplay:
        check = db.get(chat_id)
        if check:
            check.insert(0, put)
        else:
            db[chat_id] = [put]
    else:
        if chat_id not in db:
            db[chat_id] = []
        db[chat_id].append(put)
    autoclean.append(file)
    try:
        from AnnieXMedia.core.vc_state import schedule_snapshot_save

        schedule_snapshot_save(chat_id, force=True)
    except Exception:
        pass
    if forceplay or len(db.get(chat_id) or []) == 1:
        from AnnieXMedia.core.prefetch import record_played_track

        record_played_track(chat_id, put)
    elif len(db.get(chat_id) or []) >= 2:
        try:
            from AnnieXMedia.core.prefetch import schedule_prefetch_next

            schedule_prefetch_next(chat_id)
        except Exception:
            pass


async def put_queue_index(
    chat_id,
    original_chat_id,
    file,
    title,
    duration,
    user,
    vidid,
    stream,
    forceplay: Union[bool, str] = None,
):
    if "20.212.146.162" in vidid:
        try:
            dur = await asyncio.to_thread(check_duration, vidid)
            duration = seconds_to_min(dur)
        except Exception:
            duration = "ᴜʀʟ sᴛʀᴇᴀᴍ"
            dur = 0
    else:
        dur = 0
    put = {
        "title": title,
        "dur": duration,
        "streamtype": stream,
        "by": user,
        "chat_id": original_chat_id,
        "file": file,
        "vidid": vidid,
        "seconds": dur,
        "played": 0,
    }
    if forceplay:
        check = db.get(chat_id)
        if check:
            check.insert(0, put)
        else:
            db[chat_id] = [put]
    else:
        if chat_id not in db:
            db[chat_id] = []
        db[chat_id].append(put)
