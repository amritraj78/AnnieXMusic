# Authored By Certified Coders © 2025
from AnnieXMedia.core.mongo import mongodb

impdb = mongodb["pretender"]
_pretender_toggle_cache: dict[int, bool] = {}


def _valid_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def clear_pretender_cache(chat_id: int | None = None) -> None:
    if chat_id is None:
        _pretender_toggle_cache.clear()
    else:
        _pretender_toggle_cache.pop(chat_id, None)


async def usr_data(user_id: int) -> bool:
    if not _valid_int(user_id):
        return False
    try:
        return bool(await impdb.find_one({"user_id": user_id}))
    except Exception:
        return False


async def get_userdata(user_id: int):
    if not _valid_int(user_id):
        return None, None, None
    try:
        user = await impdb.find_one({"user_id": user_id})
    except Exception:
        return None, None, None
    if not user:
        return None, None, None
    return user.get("username"), user.get("first_name"), user.get("last_name")


async def add_userdata(user_id: int, username, first_name, last_name):
    if not _valid_int(user_id):
        return
    try:
        await impdb.update_one(
            {"user_id": user_id},
            {"$set": {"username": username, "first_name": first_name, "last_name": last_name}},
            upsert=True,
        )
    except Exception:
        pass


async def check_pretender(chat_id: int) -> bool:
    if not _valid_int(chat_id):
        return False
    if chat_id in _pretender_toggle_cache:
        return _pretender_toggle_cache[chat_id]
    try:
        doc = await impdb.find_one({"chat_id_toggle": chat_id})
    except Exception:
        doc = None
    if isinstance(doc, dict):
        res = bool(doc.get("enabled", True))
    else:
        try:
            from AnnieXMedia.utils.database import is_autoimposter_default

            res = await is_autoimposter_default()
        except Exception:
            res = False
    if len(_pretender_toggle_cache) > 2048:
        _pretender_toggle_cache.clear()
    _pretender_toggle_cache[chat_id] = res
    return res


async def impo_on(chat_id: int):
    if not _valid_int(chat_id):
        return
    try:
        await impdb.update_one(
            {"chat_id_toggle": chat_id},
            {"$set": {"chat_id_toggle": chat_id, "enabled": True}},
            upsert=True,
        )
        _pretender_toggle_cache[chat_id] = True
    except Exception:
        pass


async def impo_off(chat_id: int):
    if not _valid_int(chat_id):
        return
    try:
        await impdb.update_one(
            {"chat_id_toggle": chat_id},
            {"$set": {"chat_id_toggle": chat_id, "enabled": False}},
            upsert=True,
        )
        _pretender_toggle_cache[chat_id] = False
    except Exception:
        pass


async def set_all_imposter_state(enabled: bool) -> None:
    try:
        await impdb.update_many(
            {"chat_id_toggle": {"$exists": True}},
            {"$set": {"enabled": bool(enabled)}},
        )
        _pretender_toggle_cache.clear()
    except Exception:
        pass
