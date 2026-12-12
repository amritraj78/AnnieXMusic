# Authored By Certified Coders © 2025
from AnnieXMedia.core.mongo import mongodb

impdb = mongodb["pretender"]

def _valid_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


async def usr_data(user_id: int) -> bool:
    if not _valid_int(user_id):
        return False
    return bool(await impdb.find_one({"user_id": user_id}))

async def get_userdata(user_id: int):
    if not _valid_int(user_id):
        return None, None, None
    user = await impdb.find_one({"user_id": user_id})
    if not user:
        return None, None, None
    return user.get("username"), user.get("first_name"), user.get("last_name")

async def add_userdata(user_id: int, username, first_name, last_name):
    if not _valid_int(user_id):
        return
    await impdb.update_one(
        {"user_id": user_id},
        {"$set": {"username": username, "first_name": first_name, "last_name": last_name}},
        upsert=True,
    )

async def check_pretender(chat_id: int) -> bool:
    if not _valid_int(chat_id):
        return False
    doc = await impdb.find_one({"chat_id_toggle": chat_id})
    if isinstance(doc, dict):
        if "enabled" in doc:
            return bool(doc.get("enabled"))
        return True
    try:
        from AnnieXMedia.utils.database import is_autoimposter_default

        return await is_autoimposter_default()
    except Exception:
        return False


async def impo_on(chat_id: int):
    if not _valid_int(chat_id):
        return
    await impdb.update_one(
        {"chat_id_toggle": chat_id},
        {"$set": {"chat_id_toggle": chat_id, "enabled": True}},
        upsert=True,
    )


async def impo_off(chat_id: int):
    if not _valid_int(chat_id):
        return
    await impdb.update_one(
        {"chat_id_toggle": chat_id},
        {"$set": {"chat_id_toggle": chat_id, "enabled": False}},
        upsert=True,
    )


async def set_all_imposter_state(enabled: bool) -> None:
    await impdb.update_many(
        {"chat_id_toggle": {"$exists": True}},
        {"$set": {"enabled": bool(enabled)}},
    )
