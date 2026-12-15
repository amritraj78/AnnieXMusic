# Authored By Certified Coders © 2025
import random

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.core.prefetch import schedule_prefetch_next
from AnnieXMedia.core.vc_state import schedule_snapshot_save
from AnnieXMedia.misc import db
from AnnieXMedia.utils.decorators import AdminRightsCheck
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


@app.on_message(
    filters.command(["shuffle", "cshuffle"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@AdminRightsCheck
async def admins(Client, message: Message, _, chat_id):
    err_reply = None
    async with StreamController._lock_for(chat_id):
        check = db.get(chat_id)
        if not check:
            err_reply = (_["queue_2"], None)
        else:
            try:
                popped = check.pop(0)
            except Exception:
                err_reply = (_["admin_15"], close_markup(_))
            else:
                if not check:
                    check.insert(0, popped)
                    err_reply = (_["admin_15"], close_markup(_))
                else:
                    random.shuffle(check)
                    check.insert(0, popped)
    if err_reply:
        return await message.reply_text(err_reply[0], reply_markup=err_reply[1])
    schedule_snapshot_save(chat_id, force=True)
    schedule_prefetch_next(chat_id)
    user_mention = message.from_user.mention if message.from_user else "Admin"
    await message.reply_text(
        _["admin_16"].format(user_mention),
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )
