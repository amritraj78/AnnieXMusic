# Authored By Certified Coders © 2025
import asyncio
import time

from pyrogram import filters
from pyrogram.enums import ChatMembersFilter, ChatMemberStatus, ChatType, ParseMode
from pyrogram.errors import FloodWait

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import (
    get_active_chats,
    get_authuser_names,
    get_client,
    get_served_chats,
    get_served_users,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import alpha_to_int
from config import adminlist

IS_BROADCASTING = False
_admin_refresh_at: dict[int, float] = {}
_ADMIN_REFRESH_TTL = 120.0


_BROADCAST_FLAGS = {"-pin", "-pinloud", "-nobot", "-assistant", "-user"}


def _extract_flags_and_query(raw_text: str) -> tuple[set[str], str]:
    body = raw_text.split(None, 1)[1] if len(raw_text.split(None, 1)) > 1 else ""
    flags = set()
    kept = []
    for tok in body.split():
        if tok in _BROADCAST_FLAGS:
            flags.add(tok)
        else:
            kept.append(tok)
    return flags, " ".join(kept).strip()


@app.on_message(
    filters.command("broadcast")
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@language
async def braodcast_message(client, message, _):
    global IS_BROADCASTING
    if IS_BROADCASTING:
        return await message.reply_text("⚠️ A broadcast is already in progress. Please wait.")

    msg_text = message.text or message.caption or ""
    flags, query = _extract_flags_and_query(msg_text)
    if message.reply_to_message:
        x = message.reply_to_message.id
        y = message.chat.id
    else:
        if len(message.command) < 2:
            return await message.reply_text(_["broad_2"])
        if not query:
            return await message.reply_text(_["broad_8"])

    IS_BROADCASTING = True
    try:
        await message.reply_text(_["broad_1"])

        pin_loud = "-pinloud" in flags
        pin_silent = "-pin" in flags and not pin_loud

        async def _send_once_with_floodwait(factory):
            try:
                return await factory()
            except FloodWait as fw:
                flood_time = int(fw.value)
                if flood_time > 200:
                    return None
                await asyncio.sleep(flood_time + 1)
                return await factory()

        if "-nobot" not in flags:
            sent = 0
            pin = 0
            chats = []
            schats = await get_served_chats()
            for chat in schats:
                chats.append(int(chat["chat_id"]))
            for i in chats:
                try:
                    m = await _send_once_with_floodwait(
                        (lambda cid=i: app.forward_messages(cid, y, x))
                        if message.reply_to_message
                        else (lambda cid=i: app.send_message(cid, text=query, parse_mode=ParseMode.DISABLED))
                    )
                    if not m:
                        continue
                    if pin_loud:
                        try:
                            await m.pin(disable_notification=False)
                            pin += 1
                        except Exception:
                            pass
                    elif pin_silent:
                        try:
                            await m.pin(disable_notification=True)
                            pin += 1
                        except Exception:
                            pass
                    sent += 1
                    await asyncio.sleep(0.2)
                except Exception:
                    continue
            try:
                await message.reply_text(_["broad_3"].format(sent, pin))
            except Exception:
                pass

        if "-user" in flags:
            susr = 0
            served_users = []
            susers = await get_served_users()
            for user in susers:
                served_users.append(int(user["user_id"]))
            for i in served_users:
                try:
                    m = await _send_once_with_floodwait(
                        (lambda uid=i: app.forward_messages(uid, y, x))
                        if message.reply_to_message
                        else (lambda uid=i: app.send_message(uid, text=query, parse_mode=ParseMode.DISABLED))
                    )
                    if m:
                        susr += 1
                        await asyncio.sleep(0.2)
                except Exception:
                    pass
            try:
                await message.reply_text(_["broad_4"].format(susr))
            except Exception:
                pass

        if "-assistant" in flags:
            aw = await message.reply_text(_["broad_5"])
            text = _["broad_6"]
            from AnnieXMedia.core.userbot import assistants

            for num in list(assistants):
                sent = 0
                ub = await get_client(num)
                if not ub or not getattr(ub, "is_connected", False):
                    continue
                async for dialog in ub.get_dialogs():
                    chat = getattr(dialog, "chat", None)
                    if not chat or chat.type not in (
                        ChatType.GROUP,
                        ChatType.SUPERGROUP,
                        ChatType.FORUM,
                        ChatType.CHANNEL,
                    ):
                        continue
                    try:
                        m = await _send_once_with_floodwait(
                            (lambda dcid=chat.id, client_ub=ub: client_ub.forward_messages(dcid, y, x))
                            if message.reply_to_message
                            else (lambda dcid=chat.id, client_ub=ub: client_ub.send_message(dcid, text=query, parse_mode=ParseMode.DISABLED))
                        )
                        if m:
                            sent += 1
                            await asyncio.sleep(3)
                    except Exception:
                        continue
                text += _["broad_7"].format(num, sent)
            try:
                await aw.edit_text(text)
            except Exception:
                pass
    finally:
        IS_BROADCASTING = False


async def auto_clean():
    while True:
        try:
            await asyncio.sleep(15)
            served_chats = await get_active_chats()
            active_set = set(served_chats)
            for stale_cid in list(_admin_refresh_at.keys()):
                if stale_cid not in active_set:
                    _admin_refresh_at.pop(stale_cid, None)
            now = time.monotonic()
            stale_chats = [
                chat_id
                for chat_id in served_chats
                if not (chat_id in adminlist and (now - _admin_refresh_at.get(chat_id, 0.0)) < _ADMIN_REFRESH_TTL)
            ]
            if stale_chats:
                refresh_sem = asyncio.Semaphore(6)

                async def _refresh_chat_admins(chat_id: int) -> None:
                    async with refresh_sem:
                        try:
                            new_admins = []
                            async for user in app.get_chat_members(
                                chat_id, filter=ChatMembersFilter.ADMINISTRATORS
                            ):
                                u = getattr(user, "user", None)
                                priv = getattr(user, "privileges", None)
                                if u and (
                                    user.status == ChatMemberStatus.OWNER
                                    or (priv and getattr(priv, "can_manage_video_chats", False))
                                ):
                                    new_admins.append(u.id)
                            authusers = await get_authuser_names(chat_id)
                            for user in authusers:
                                user_id = await alpha_to_int(user)
                                new_admins.append(user_id)
                            adminlist[chat_id] = new_admins
                            _admin_refresh_at[chat_id] = time.monotonic()
                        except Exception:
                            return

                await asyncio.gather(*(_refresh_chat_admins(cid) for cid in stale_chats))
        except asyncio.CancelledError:
            raise
        except Exception:
            await asyncio.sleep(5)


_broadcast_clean_task: asyncio.Task | None = None


def ensure_broadcast_clean_running() -> bool:
    """Start or restart the broadcast admin-cache refresher task if stopped."""
    global _broadcast_clean_task
    if _broadcast_clean_task is not None and not _broadcast_clean_task.done():
        return False
    try:
        _broadcast_clean_task = asyncio.get_running_loop().create_task(
            auto_clean(), name="broadcast_auto_clean"
        )
        return True
    except RuntimeError:
        return False


ensure_broadcast_clean_running()
