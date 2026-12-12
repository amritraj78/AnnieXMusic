# Authored By Certified Coders © 2025
from datetime import datetime, timedelta, timezone
from pymongo import ReturnDocument

from AnnieXMedia.core.mongo import mongodb

_col = mongodb["welcome"]


async def is_on(chat_id: int) -> bool:
    try:
        doc = await _col.find_one({"_id": chat_id}, {"state": 1})
    except Exception:
        doc = None
    if isinstance(doc, dict) and "state" in doc:
        return doc.get("state") == "on"
    try:
        from AnnieXMedia.utils.database import is_autowelcome_default

        return await is_autowelcome_default()
    except Exception:
        return True


async def set_all_welcome_state(enabled: bool) -> None:
    flag = "on" if enabled else "off"
    try:
        await _col.update_many({}, {"$set": {"state": flag}, "$unset": {"cool_until": ""}})
    except Exception:
        pass


async def set_state(chat_id: int, flag: str) -> None:
    if flag not in ("on", "off"):
        raise ValueError("flag must be 'on' or 'off'")
    try:
        await _col.update_one(
            {"_id": chat_id},
            {"$set": {"state": flag}, "$unset": {"cool_until": ""}},
            upsert=True,
        )
    except Exception:
        pass


async def bump(chat_id: int, time_window: int = 8) -> int:
    """Atomically increment burst join counter inside window, avoiding raid-count race conditions."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=time_window)
    try:
        doc = await _col.find_one_and_update(
            {"_id": chat_id},
            [
                {
                    "$set": {
                        "join_cnt": {
                            "$cond": {
                                "if": {"$gte": [{"$ifNull": ["$last_ts", datetime.min.replace(tzinfo=timezone.utc)]}, cutoff]},
                                "then": {"$add": [{"$ifNull": ["$join_cnt", 0]}, 1]},
                                "else": 1,
                            }
                        },
                        "last_ts": now,
                    }
                }
            ],
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int((doc or {}).get("join_cnt") or 1)
    except Exception:
        doc = await _col.find_one_and_update(
            {"_id": chat_id},
            {"$set": {"last_ts": now}, "$inc": {"join_cnt": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return int((doc or {}).get("join_cnt") or 1)


async def cool(chat_id: int, cool_minutes: int = 10) -> None:
    now = datetime.now(timezone.utc)
    await _col.update_one(
        {"_id": chat_id},
        {
            "$set": {
                "state": "off",
                "cool_until": now + timedelta(minutes=cool_minutes),
            }
        },
        upsert=True,
    )


async def auto_on(chat_id: int) -> bool:
    """Atomically re-enable welcome once cooldown expires, returning True at most once."""
    now = datetime.now(timezone.utc)
    prev = await _col.find_one_and_update(
        {"_id": chat_id, "cool_until": {"$lte": now}},
        {"$set": {"state": "on"}, "$unset": {"cool_until": ""}},
        return_document=ReturnDocument.BEFORE,
    )
    return bool(prev)
