# Authored By Certified Coders © 2025
import os
import socket
import time

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus

from config import HEROKU_API_KEY, HEROKU_APP_NAME, OWNER_ID
from AnnieXMedia.core.mongo import mongodb
from .logging import LOGGER

SUDOERS = filters.user()
COMMANDERS = [ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER]
HAPP = None
db = {}
_boot_ = time.time()


def is_heroku():
    if os.getenv("DYNO") or (HEROKU_API_KEY and HEROKU_APP_NAME):
        return True
    if any(os.getenv(k) for k in ("KOYEB_APP_NAME", "KOYEB_SERVICE_ID", "RENDER_SERVICE_ID", "RAILWAY_ENVIRONMENT")):
        return False
    return "heroku" in socket.gethostname().lower()


def dbb():
    global db
    db = {}
    LOGGER(__name__).info("ᴅᴀᴛᴀʙᴀsᴇ ʟᴏᴀᴅᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ💗")

async def sudo():
    global SUDOERS
    SUDOERS.add(OWNER_ID)
    try:
        sudoersdb = mongodb.sudoers
        data = await sudoersdb.find_one({"sudo": "sudo"}) or {}
        raw_sudo = data.get("sudoers")
        sudoers = list(raw_sudo) if isinstance(raw_sudo, (list, tuple, set)) else []

        if OWNER_ID not in sudoers:
            sudoers.append(OWNER_ID)
            await sudoersdb.update_one(
                {"sudo": "sudo"}, {"$set": {"sudoers": sudoers}}, upsert=True
            )

        for user_id in sudoers:
            if isinstance(user_id, int) and not isinstance(user_id, bool):
                SUDOERS.add(user_id)
    except Exception as exc:
        LOGGER(__name__).warning(f"Sudoers DB fallback to OWNER_ID ({type(exc).__name__})")
        try:
            from AnnieXMedia.core.self_heal import report_and_heal_error

            report_and_heal_error(exc, source="sudo_boot")
        except Exception:
            pass

    LOGGER(__name__).info("sᴜᴅᴏ ᴜsᴇʀs ᴅᴏɴᴇ..")

def heroku():
    global HAPP
    if is_heroku():
        if HEROKU_API_KEY and HEROKU_APP_NAME:
            try:
                import heroku3

                Heroku = heroku3.from_key(HEROKU_API_KEY)
                HAPP = Heroku.app(HEROKU_APP_NAME)
                LOGGER(__name__).info("ʜᴇʀᴏᴋᴜ ᴀᴘᴘ ᴄᴏɴғɪɢᴜʀᴇᴅ..")
            except Exception:
                LOGGER(__name__).warning("ʏᴏᴜ sʜᴏᴜʟᴅ ʜᴀᴠᴇ ɴᴏᴛ ғɪʟʟᴇᴅ ʜᴇʀᴏᴋᴜ ᴀᴘᴘ ɴᴀᴍᴇ ᴏʀ ᴀᴘɪ ᴋᴇʏ ᴄᴏʀʀᴇᴄᴛʟʏ ᴘʟᴇᴀsᴇ ᴄʜᴇᴄᴋ ɪᴛ...")
