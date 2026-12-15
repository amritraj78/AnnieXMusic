# Authored By Certified Coders © 2025
import contextlib
import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.utils import extract_user, int_to_alpha
from AnnieXMedia.utils.database import (
    delete_authuser,
    get_authuser,
    get_authuser_names,
    save_authuser,
)
from AnnieXMedia.utils.decorators import AdminActual, language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS, adminlist


@app.on_message(filters.command("auth") & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminActual
async def auth(client, message: Message, _):
    if not message.reply_to_message:
        if len(message.command) != 2:
            return await message.reply_text(_["general_1"])
    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    token = await int_to_alpha(user.id)
    _check = await get_authuser_names(message.chat.id)
    if len(_check) >= 25:
        return await message.reply_text(_["auth_1"])
    if token not in _check:
        admin_id = message.from_user.id if message.from_user else (message.sender_chat.id if message.sender_chat else 0)
        admin_name = message.from_user.first_name if message.from_user else (message.sender_chat.title if message.sender_chat else "Admin")
        assis = {
            "auth_user_id": user.id,
            "auth_name": user.first_name,
            "admin_id": admin_id,
            "admin_name": admin_name,
        }
        get = adminlist.get(message.chat.id)
        if get is not None and user.id not in get:
            get.append(user.id)
        await save_authuser(message.chat.id, token, assis)
        return await message.reply_text(_["auth_2"].format(user.mention), parse_mode=ParseMode.HTML)
    return await message.reply_text(_["auth_3"].format(user.mention), parse_mode=ParseMode.HTML)


@app.on_message(filters.command("unauth") & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminActual
async def unauthusers(client, message: Message, _):
    if not message.reply_to_message:
        if len(message.command) != 2:
            return await message.reply_text(_["general_1"])
    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    token = await int_to_alpha(user.id)
    deleted = await delete_authuser(message.chat.id, token)
    get = adminlist.get(message.chat.id)
    if get and user.id in get:
        keep_admin = False
        with contextlib.suppress(Exception):
            cmem = await app.get_chat_member(message.chat.id, user.id)
            keep_admin = bool(
                cmem
                and (
                    cmem.status == ChatMemberStatus.OWNER
                    or (cmem.privileges and cmem.privileges.can_manage_video_chats)
                )
            )
        if not keep_admin:
            get.remove(user.id)
    if deleted:
        return await message.reply_text(_["auth_4"].format(user.mention), parse_mode=ParseMode.HTML)
    return await message.reply_text(_["auth_5"].format(user.mention), parse_mode=ParseMode.HTML)


@app.on_message(
    filters.command(["authlist", "authusers"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@language
async def authusers(client, message: Message, _):
    from AnnieXMedia.utils.database import _get_authusers

    notes_map = await _get_authusers(message.chat.id)
    if not notes_map:
        return await message.reply_text(_["setting_4"])
    mystic = await message.reply_text(_["auth_6"])
    notes_list = []
    uids = []
    for _umm in notes_map.values():
        if not isinstance(_umm, dict):
            continue
        user_id = _umm.get("auth_user_id")
        admin_id = _umm.get("admin_id")
        if user_id is None or admin_id is None:
            continue
        notes_list.append(_umm)
        uids.append(user_id)
    users_map = {}
    for i in range(0, len(uids), 100):
        with contextlib.suppress(Exception):
            fetched = await app.get_users(uids[i : i + 100])
            if not isinstance(fetched, list):
                fetched = [fetched]
            for u in fetched:
                if u:
                    users_map[u.id] = u
    j = 0
    text = _["auth_7"].format(html.escape(message.chat.title or "Chat"))
    for _umm in notes_list:
        user_id = _umm.get("auth_user_id")
        u_obj = users_map.get(user_id)
        disp_user = (u_obj.first_name if u_obj and u_obj.first_name else None) or _umm.get("auth_name") or str(user_id)
        j += 1
        user = html.escape(str(disp_user))
        admin_id = _umm.get("admin_id")
        admin_name = html.escape(str(_umm.get("admin_name") or "Admin"))
        entry = (
            f"{j}➤ {user}[<code>{user_id}</code>]\n"
            f"   {_['auth_8']} {admin_name}[<code>{admin_id}</code>]\n\n"
        )
        if len(text) + len(entry) < 3900:
            text += entry
    with contextlib.suppress(Exception):
        await mystic.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=close_markup(_))
    
