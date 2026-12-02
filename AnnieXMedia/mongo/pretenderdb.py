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
    return bool(await impdb.find_one({"chat_id_toggle": chat_id}))

async def impo_on(chat_id: int):
    if not _valid_int(chat_id):
        return
    await impdb.update_one({"chat_id_toggle": chat_id}, {"$set": {"chat_id_toggle": chat_id}}, upsert=True)

async def impo_off(chat_id: int):
    if not _valid_int(chat_id):
        return
    await impdb.delete_one({"chat_id_toggle": chat_id})
