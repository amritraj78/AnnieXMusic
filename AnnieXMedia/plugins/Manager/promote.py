# Authored By Certified Coders © 2025
"""
-------------------------------------------------------------------------
Promotion and demotion commands with edge‑case handling and time‑bound promotions.

• /promote      – limited‑rights promote
• /fullpromote  – full‑rights promote
• /demote       – remove all admin rights
• /tempadmin    – promote for given time, then auto‑demote

All commands accept reply, @username, or user‑ID, with graceful usage hints.
-------------------------------------------------------------------------
"""

import asyncio
import contextlib
import html
import time
from typing import Optional

from pyrogram import filters, enums
from pyrogram.enums import ParseMode
from pyrogram.errors import ChatAdminRequired, UserAdminInvalid, UserNotParticipant, RPCError
from pyrogram.types import ChatAdministratorRights, Message

from AnnieXMedia import app
from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.utils.decorator import admin_required
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.permissions import extract_user_and_title, mention, parse_time

_tempadmins_col = mongodb.tempadmins
_demote_tasks: dict[tuple[int, int], asyncio.Task] = {}


# ────────────────────────────────────────────────────────────
# Privilege presets
# ────────────────────────────────────────────────────────────
_LIMITED_PRIVS = ChatAdministratorRights(
    can_change_info=False,
    can_delete_messages=True,
    can_invite_users=True,
    can_pin_messages=True,
    can_restrict_members=False,
    can_promote_members=False,
    can_manage_chat=True,
    can_manage_video_chats=True,
    is_anonymous=False,
)

_FULL_PRIVS = ChatAdministratorRights(
    can_manage_chat=True,
    can_change_info=True,
    can_delete_messages=True,
    can_invite_users=True,
    can_restrict_members=True,
    can_pin_messages=True,
    can_promote_members=True,
    can_manage_video_chats=True,
    is_anonymous=False,
)

_DEMOTE_PRIVS = ChatAdministratorRights(
    can_change_info=False,
    can_delete_messages=False,
    can_invite_users=False,
    can_pin_messages=False,
    can_restrict_members=False,
    can_promote_members=False,
    can_manage_chat=False,
    can_manage_video_chats=False,
    is_anonymous=False,
)

# ────────────────────────────────────────────────────────────
# Usage strings
# ────────────────────────────────────────────────────────────
_USAGES = {
    "promote":     "/promote @user [title] — or reply with /promote [title]",
    "fullpromote": "/fullpromote @user [title] — or reply with /fullpromote [title]",
    "demote":      "/demote @user — or reply with /demote",
    "tempadmin":   "/tempadmin @user <time> [title] — or reply with /tempadmin <time> [title]",
}

def _usage(cmd: str) -> str:
    return _USAGES.get(cmd, "Invalid usage.")

async def _info(msg: Message, text: str):
    await msg.reply_text(text)

def _replied_msg(message: Message):
    rep = getattr(message, "reply_to_message", None)
    if rep and not getattr(rep, "forum_topic_created", None):
        return rep
    return None

def _format_success(action: str, chat: Message, uid: int, name: str, title: Optional[str] = None) -> str:
    chat_name = html.escape(chat.chat.title or "this chat")
    user_m    = mention(uid, name)
    if chat.from_user:
        admin_m = mention(chat.from_user.id, chat.from_user.first_name)
    elif chat.sender_chat:
        admin_m = mention(chat.sender_chat.id, chat.sender_chat.title)
    else:
        admin_m = "Admin"
    text = (
        f"» {html.escape(action)} ᴀ ᴜsᴇʀ ɪɴ {chat_name}\n"
        f" ᴜsᴇʀ  : {user_m}\n"
        f" ᴀᴅᴍɪɴ : {admin_m}"
    )
    if title:
        text += f"\nTitle: {html.escape(title)}"
    return text

# ────────────────────────────────────────────────────────────
# /promote
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("promote") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_promote_members")
async def promote_command(client, message: Message):
    if len(message.command) == 1 and not _replied_msg(message):
        return await _info(message, _usage("promote"))

    uid, name, title = await extract_user_and_title(message, client)
    if not uid:
        return

    try:
        member = await client.get_chat_member(message.chat.id, uid)
    except UserNotParticipant:
        return await _info(message, "User is not a member of this chat.")
    except RPCError as e:
        return await _info(message, f"Failed to check user: {html.escape(str(e))}")

    if member.status in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER):
        return await _info(message, "User is already an admin or owner.")

    try:
        await client.promote_chat_member(
            chat_id=message.chat.id,
            user_id=uid,
            privileges=_LIMITED_PRIVS,
        )
        if title:
            try:
                await client.set_administrator_title(message.chat.id, uid, title)
            except (ValueError, RPCError):
                title = "⚠️ Couldn’t set custom title (not a supergroup)"
        await message.reply_text(_format_success("Promoted", message, uid, name, title), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need promote permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot promote that user.")
    except RPCError as e:
        await message.reply_text(f"Failed to promote user: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /fullpromote
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("fullpromote") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_promote_members")
async def fullpromote_command(client, message: Message):
    if len(message.command) == 1 and not _replied_msg(message):
        return await _info(message, _usage("fullpromote"))

    uid, name, title = await extract_user_and_title(message, client)
    if not uid:
        return

    try:
        member = await client.get_chat_member(message.chat.id, uid)
    except UserNotParticipant:
        return await _info(message, "User is not a member of this chat.")
    except RPCError as e:
        return await _info(message, f"Failed to check user: {html.escape(str(e))}")

    if member.status in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER):
        return await _info(message, "User is already an admin or owner.")

    try:
        await client.promote_chat_member(
            chat_id=message.chat.id,
            user_id=uid,
            privileges=_FULL_PRIVS,
        )
        if title:
            try:
                await client.set_administrator_title(message.chat.id, uid, title)
            except (ValueError, RPCError):
                title = "⚠️ Couldn’t set custom title (not a supergroup)"
        await message.reply_text(_format_success("Fully promoted", message, uid, name, title), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need promote permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot promote that user.")
    except RPCError as e:
        await message.reply_text(f"Failed to promote user: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /demote
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("demote") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_promote_members")
async def demote_command(client, message: Message):
    if len(message.command) == 1 and not _replied_msg(message):
        return await _info(message, _usage("demote"))

    uid, name, _ = await extract_user_and_title(message, client)
    if not uid:
        return

    try:
        member = await client.get_chat_member(message.chat.id, uid)
    except UserNotParticipant:
        return await _info(message, "User is not a member of this chat.")
    except RPCError as e:
        return await _info(message, f"Failed to check user: {html.escape(str(e))}")

    if member.status == enums.ChatMemberStatus.OWNER:
        return await _info(message, "I cannot demote the group owner.")
    if member.status != enums.ChatMemberStatus.ADMINISTRATOR:
        return await _info(message, "User is not an admin.")

    try:
        await client.promote_chat_member(
            chat_id=message.chat.id,
            user_id=uid,
            privileges=_DEMOTE_PRIVS,
        )
        with contextlib.suppress(Exception):
            await _tempadmins_col.delete_one({"chat_id": message.chat.id, "user_id": uid})
        await message.reply_text(_format_success("Demoted", message, uid, name), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need promote permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot demote that user.")
    except RPCError as e:
        await message.reply_text(f"Failed to demote user: {html.escape(str(e))}")


async def _schedule_temp_demote(client, chat_id: int, uid: int, name: str, label: str, demote_at: float) -> None:
    key = (int(chat_id), int(uid))
    prev = _demote_tasks.pop(key, None)
    if prev is not None and not prev.done():
        prev.cancel()

    async def _worker():
        clear_db = False
        try:
            delay = max(0.0, demote_at - time.time())
            if delay > 0:
                await asyncio.sleep(delay)
            await client.promote_chat_member(
                chat_id=chat_id,
                user_id=uid,
                privileges=_DEMOTE_PRIVS,
            )
            clear_db = True
            with contextlib.suppress(Exception):
                await client.send_message(
                    chat_id,
                    f"Auto‑demoted {mention(uid, name)} after {html.escape(label)}.",
                    parse_mode=ParseMode.HTML,
                )
        except (ChatAdminRequired, UserAdminInvalid, UserNotParticipant):
            clear_db = True
        except RPCError as rpc_err:
            err_name = type(rpc_err).__name__
            if err_name in ("ChannelInvalid", "ChannelPrivate", "PeerIdInvalid", "UserIdInvalid"):
                clear_db = True
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        finally:
            if _demote_tasks.get(key) is asyncio.current_task():
                _demote_tasks.pop(key, None)
            if clear_db:
                with contextlib.suppress(Exception):
                    await _tempadmins_col.delete_one({"chat_id": chat_id, "user_id": uid})

    _demote_tasks[key] = spawn_task(_worker(), name=f"tempadmin_demote_{chat_id}_{uid}")


async def restore_pending_tempadmins() -> int:
    """Re-arm any persisted /tempadmin auto-demotions after a bot restart."""
    restored = 0
    try:
        async for doc in _tempadmins_col.find({}):
            cid = doc.get("chat_id")
            uid = doc.get("user_id")
            if cid is None or uid is None:
                continue
            await _schedule_temp_demote(
                app,
                int(cid),
                int(uid),
                str(doc.get("name") or "User"),
                str(doc.get("label") or "timer"),
                float(doc.get("demote_at") or 0.0),
            )
            restored += 1
    except Exception:
        pass
    return restored


# ────────────────────────────────────────────────────────────
# /tempadmin
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("tempadmin") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_promote_members")
async def tempadmin_command(client, message: Message):
    rep = _replied_msg(message)
    if ((not rep and len(message.command) < 3) or
        (rep and len(message.command) < 2)):
        return await _info(message, _usage("tempadmin"))

    raw_text = (message.text or message.caption or "").strip()
    if rep:
        user = message.reply_to_message.from_user
        if not user:
            return await message.reply_text("I cannot promote a channel or anonymous admin.")
        time_arg = message.command[1]
        parts = raw_text.split(None, 2)
        title = parts[2].strip() if len(parts) > 2 else None
    else:
        try:
            user = await client.get_users(message.command[1])
        except Exception:
            user = None
        if not user:
            return await message.reply_text("I can’t find that user.")
        time_arg = message.command[2]
        parts = raw_text.split(None, 3)
        title = parts[3].strip() if len(parts) > 3 else None

    delta = parse_time(time_arg)
    if not delta or delta.total_seconds() <= 0:
        return await message.reply_text("Invalid time format. Use s/m/h/d suffix.")

    uid, name = user.id, user.first_name
    try:
        member = await client.get_chat_member(message.chat.id, uid)
    except UserNotParticipant:
        return await _info(message, "User is not a member of this chat.")
    except RPCError as e:
        return await _info(message, f"Failed to check user: {html.escape(str(e))}")

    if member.status in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER):
        return await _info(message, "User is already an admin or owner.")

    try:
        await client.promote_chat_member(
            chat_id=message.chat.id,
            user_id=uid,
            privileges=_LIMITED_PRIVS,
        )
        if title:
            try:
                await client.set_administrator_title(message.chat.id, uid, title)
            except (ValueError, RPCError):
                title = "⚠️ Couldn’t set custom title (not a supergroup)"
        await message.reply_text(
            _format_success(f"Temp‑promoted for {time_arg}", message, uid, name, title),
            parse_mode=ParseMode.HTML,
        )
    except ChatAdminRequired:
        return await message.reply_text("I need promote permissions.")
    except UserAdminInvalid:
        return await message.reply_text("I cannot promote that user.")
    except RPCError as e:
        return await message.reply_text(f"Failed to promote user: {html.escape(str(e))}")

    demote_at = time.time() + delta.total_seconds()
    with contextlib.suppress(Exception):
        await _tempadmins_col.update_one(
            {"chat_id": message.chat.id, "user_id": uid},
            {"$set": {"name": name, "label": time_arg, "demote_at": demote_at}},
            upsert=True,
        )
    await _schedule_temp_demote(client, message.chat.id, uid, name, time_arg, demote_at)
