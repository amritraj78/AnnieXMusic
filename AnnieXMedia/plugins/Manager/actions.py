# Authored By Certified Coders © 2025
"""
-------------------------------------------------------------------------
Single-user moderation commands with complete edge-case handling.

• /ban     – ban a user
• /unban   – unban a user
• /mute    – mute a user
• /unmute  – unmute a user
• /tmute   – temporary mute (e.g., /tmute @user 1h)
• /kick    – kick a user (auto-unban after 2s)
• /dban    – delete message & ban (reply only)
• /sban    – silent ban (no notification)
• /kickme  – user self-kick (auto-unban after 3s)
• /tban    – temporary ban (e.g., /tban @user 1d)

All commands accept reply, @username, or user-ID.
Usage hints, duplicate-state checks, and safe RPC handling throughout.
-------------------------------------------------------------------------
"""

import asyncio
import contextlib
import datetime as dt
import html
from typing import Optional

from pyrogram import filters, enums
from pyrogram.enums import ParseMode
from pyrogram.errors import ChatAdminRequired, UserAdminInvalid, UserNotParticipant, RPCError
from pyrogram.types import Message, ChatPermissions

from AnnieXMedia import app
from AnnieXMedia.utils.decorator import admin_required
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.permissions import extract_user_and_reason, mention, parse_time

# ────────────────────────────────────────────────────────────
# Constants & Helpers
# ────────────────────────────────────────────────────────────
_DEF_MUTE_PERMS = ChatPermissions()

_USAGES = {
    "ban":    "/ban @user [reason] — or reply with /ban [reason]",
    "unban":  "/unban @user [reason] — or reply with /unban [reason]",
    "mute":   "/mute @user [reason] — or reply with /mute [reason]",
    "unmute": "/unmute @user [reason] — or reply with /unmute [reason]",
    "tmute":  "/tmute @user <time> [reason] — or reply with /tmute <time> [reason]",
    "kick":   "/kick @user [reason] — or reply with /kick [reason]",
    "dban":   "Reply to a user's message with /dban [reason]",
    "sban":   "/sban @user — or reply with /sban",
    "tban":   "/tban @user <time> [reason] — or reply with /tban <time> [reason]",
    "kickme": "/kickme — kick yourself from the group",
}

def _usage(cmd: str) -> str:
    return _USAGES.get(cmd, "Invalid usage.")

def _format_success(action: str, msg: Message, uid: int, name: str, reason: Optional[str]) -> str:
    chat = html.escape(msg.chat.title or "this chat")
    user_m  = mention(uid, name)
    if msg.from_user:
        admin_m = mention(msg.from_user.id, msg.from_user.first_name)
    elif msg.sender_chat:
        admin_m = mention(msg.sender_chat.id, msg.sender_chat.title)
    else:
        admin_m = "Admin"
    text = (
        f"» {html.escape(action)} ᴀ ᴜsᴇʀ ɪɴ {chat}\n"
        f" ᴜsᴇʀ  : {user_m}\n"
        f" ᴀᴅᴍɪɴ : {admin_m}"
    )
    if reason:
        text += f"\nReason: {html.escape(reason)}"
    return text

async def _get_member_safe(client, chat_id: int, user_id: int):
    try:
        return await client.get_chat_member(chat_id, user_id)
    except (UserNotParticipant, RPCError):
        return None

async def _get_bot_member(client, chat_id: int):
    me = await client.get_me()
    return await _get_member_safe(client, chat_id, me.id)

def _is_admin_status(status: enums.ChatMemberStatus) -> bool:
    return status in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER)

def _replied_msg(message: Message):
    rep = getattr(message, "reply_to_message", None)
    if rep and not getattr(rep, "forum_topic_created", None):
        return rep
    return None

# ────────────────────────────────────────────────────────────
# /ban
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("ban") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def ban_cmd(client, message: Message):
    if len(message.command) == 1 and not _replied_msg(message):
        return await message.reply_text(_usage("ban"))

    uid, name, reason = await extract_user_and_reason(message, client)
    if not uid:
        return

    target = await _get_member_safe(client, message.chat.id, uid)
    if target and _is_admin_status(target.status):
        return await message.reply_text("I cannot ban an admin or the group owner.")

    if target and target.status == enums.ChatMemberStatus.BANNED:
        return await message.reply_text("User is already banned.")

    try:
        await client.ban_chat_member(message.chat.id, uid)
        await message.reply_text(_format_success("Ban", message, uid, name, reason), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need ban permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot ban an admin.")
    except RPCError as e:
        await message.reply_text(f"Failed to ban: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /unban
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("unban") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def unban_cmd(client, message: Message):
    if len(message.command) == 1 and not _replied_msg(message):
        return await message.reply_text(_usage("unban"))

    uid, name, reason = await extract_user_and_reason(message, client)
    if not uid:
        return
    mem = await _get_member_safe(client, message.chat.id, uid)
    if not mem or mem.status != enums.ChatMemberStatus.BANNED:
        return await message.reply_text("User is not banned.")

    try:
        await client.unban_chat_member(message.chat.id, uid)
        await message.reply_text(_format_success("Unban", message, uid, name, reason), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need unban permissions.")
    except RPCError as e:
        await message.reply_text(f"Failed to unban: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /mute
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("mute") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def mute_cmd(client, message: Message):
    if len(message.command) == 1 and not _replied_msg(message):
        return await message.reply_text(_usage("mute"))

    uid, name, reason = await extract_user_and_reason(message, client)
    if not uid:
        return

    target = await _get_member_safe(client, message.chat.id, uid)
    if target and _is_admin_status(target.status):
        return await message.reply_text("I cannot mute an admin or the group owner.")

    if (
        target
        and target.status == enums.ChatMemberStatus.RESTRICTED
        and getattr(target.permissions, "can_send_messages", None) is False
    ):
        return await message.reply_text("User is already muted.")

    try:
        await client.restrict_chat_member(message.chat.id, uid, _DEF_MUTE_PERMS)
        await message.reply_text(_format_success("Mute", message, uid, name, reason), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need mute permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot mute an admin.")
    except RPCError as e:
        await message.reply_text(f"Failed to mute: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /unmute
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("unmute") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def unmute_cmd(client, message: Message):
    if len(message.command) == 1 and not _replied_msg(message):
        return await message.reply_text(_usage("unmute"))

    uid, name, reason = await extract_user_and_reason(message, client)
    if not uid:
        return
    mem = await _get_member_safe(client, message.chat.id, uid)
    if not mem or mem.status != enums.ChatMemberStatus.RESTRICTED:
        return await message.reply_text("User is not muted.")

    perms = ChatPermissions(
        can_send_messages=True,
        can_send_media_messages=True,
        can_send_polls=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
        can_invite_users=True,
    )
    try:
        await client.restrict_chat_member(message.chat.id, uid, perms)
        await message.reply_text(_format_success("Unmute", message, uid, name, reason), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need unmute permissions.")
    except RPCError as e:
        await message.reply_text(f"Failed to unmute: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /tmute
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("tmute") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def tmute_cmd(client, message: Message):
    rep = _replied_msg(message)
    if ((not rep and len(message.command) < 3) or
        (rep and len(message.command) < 2)):
        return await message.reply_text(_usage("tmute"))

    raw_text = (message.text or message.caption or "").strip()
    if rep:
        user = message.reply_to_message.from_user
        if not user:
            return await message.reply_text("I cannot mute a channel or anonymous admin.")
        time_arg = message.command[1]
        parts = raw_text.split(None, 2)
        reason = parts[2].strip() if len(parts) > 2 else None
    else:
        try:
            user = await client.get_users(message.command[1])
        except Exception:
            user = None
        if not user:
            return await message.reply_text("I can’t find that user.")
        time_arg = message.command[2]
        parts = raw_text.split(None, 3)
        reason = parts[3].strip() if len(parts) > 3 else None

    target = await _get_member_safe(client, message.chat.id, user.id)
    if target and _is_admin_status(target.status):
        return await message.reply_text("I cannot mute an admin or the group owner.")

    delta = parse_time(time_arg)
    if not delta:
        return await message.reply_text("Invalid time format. Use s/m/h/d suffix.")

    until = dt.datetime.now(dt.timezone.utc) + delta
    try:
        await client.restrict_chat_member(message.chat.id, user.id, _DEF_MUTE_PERMS, until_date=until)
        await message.reply_text(
            _format_success(f"Mute for {time_arg}", message, user.id, user.first_name, reason),
            parse_mode=ParseMode.HTML,
        )
    except ChatAdminRequired:
        await message.reply_text("I need mute permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot mute an admin.")
    except RPCError as e:
        await message.reply_text(f"Failed to mute: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /kick
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("kick") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def kick_cmd(client, message: Message):
    if len(message.command) == 1 and not message.reply_to_message:
        return await message.reply_text(_usage("kick"))

    uid, name, reason = await extract_user_and_reason(message, client)
    if not uid:
        return

    target = await _get_member_safe(client, message.chat.id, uid)
    if target and _is_admin_status(target.status):
        return await message.reply_text("I cannot kick an admin or the group owner.")

    try:
        await client.ban_chat_member(message.chat.id, uid)
        await asyncio.sleep(2)
        await client.unban_chat_member(message.chat.id, uid)
        await message.reply_text(_format_success("Kick", message, uid, name, reason), parse_mode=ParseMode.HTML)
    except ChatAdminRequired:
        await message.reply_text("I need ban permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot kick an admin.")
    except RPCError as e:
        await message.reply_text(f"Failed to kick: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /dban
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("dban") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members", "can_delete_messages")
async def dban_cmd(client, message: Message):
    if not _replied_msg(message):
        return await message.reply_text(_usage("dban"))

    user = message.reply_to_message.from_user
    if not user:
        return await message.reply_text("I cannot ban a channel or anonymous admin.")
    raw_parts = (message.text or message.caption or "").split(None, 1)
    reason = raw_parts[1] if len(raw_parts) > 1 else None

    target = await _get_member_safe(client, message.chat.id, user.id)
    if target and _is_admin_status(target.status):
        return await message.reply_text("I cannot ban an admin or the group owner.")

    try:
        await client.ban_chat_member(message.chat.id, user.id)
        with contextlib.suppress(Exception):
            await message.reply_to_message.delete()
        await message.reply_text(
            _format_success("Ban", message, user.id, user.first_name, reason),
            parse_mode=ParseMode.HTML,
        )
    except ChatAdminRequired:
        await message.reply_text("I need ban & delete permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot ban an admin.")
    except RPCError as e:
        await message.reply_text(f"Failed to ban: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /sban
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("sban") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def sban_cmd(client, message: Message):
    if len(message.command) == 1 and not message.reply_to_message:
        return await message.reply_text(_usage("sban"))

    uid, _, _ = await extract_user_and_reason(message, client)
    if not uid:
        return

    target = await _get_member_safe(client, message.chat.id, uid)
    if target and _is_admin_status(target.status):
        return await message.reply_text("I cannot ban an admin or the group owner.")

    try:
        await client.ban_chat_member(message.chat.id, uid)
        with contextlib.suppress(Exception):
            await message.delete()  # silent
    except ChatAdminRequired:
        await message.reply_text("I need ban permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot ban an admin.")
    except RPCError as e:
        await message.reply_text(f"Failed to ban: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /kickme
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("kickme") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def kickme_cmd(client, message: Message):
    if message.chat.type == enums.ChatType.PRIVATE:
        return

    if not message.from_user:
        return await message.reply_text("You are an anonymous admin or channel. I cannot kick you.")

    target = await _get_member_safe(client, message.chat.id, message.from_user.id)
    if target and _is_admin_status(target.status):
        return await message.reply_text("Nice try, boss 😅 I can’t kick admins or the owner.")

    bot_mem = await _get_bot_member(client, message.chat.id)
    bot_priv = getattr(bot_mem, "privileges", None) if bot_mem else None
    if not bot_priv or not getattr(bot_priv, "can_restrict_members", False):
        return await message.reply_text("I need ban permissions to kick you. Ask an admin to enable it.")

    try:
        await client.ban_chat_member(message.chat.id, message.from_user.id)
        await asyncio.sleep(3)
        await client.unban_chat_member(message.chat.id, message.from_user.id)
        await message.reply_text("Kicked so hard, your ancestors felt it. 👟💥")
    except ChatAdminRequired:
        await message.reply_text("I need ban permissions.")
    except UserAdminInvalid:
        await message.reply_text("I can’t kick admins or the owner.")
    except RPCError as e:
        await message.reply_text(f"Failed to kick: {html.escape(str(e))}")

# ────────────────────────────────────────────────────────────
# /tban
# ────────────────────────────────────────────────────────────
@app.on_message(filters.command("tban") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@admin_required("can_restrict_members")
async def tban_cmd(client, message: Message):
    rep = _replied_msg(message)
    if ((not rep and len(message.command) < 3) or
        (rep and len(message.command) < 2)):
        return await message.reply_text(_usage("tban"))

    raw_text = (message.text or message.caption or "").strip()
    if rep:
        user = message.reply_to_message.from_user
        if not user:
            return await message.reply_text("I cannot ban a channel or anonymous admin.")
        time_arg = message.command[1]
        parts = raw_text.split(None, 2)
        reason = parts[2].strip() if len(parts) > 2 else None
    else:
        try:
            user = await client.get_users(message.command[1])
        except Exception:
            user = None
        if not user:
            return await message.reply_text("I can’t find that user.")
        time_arg = message.command[2]
        parts = raw_text.split(None, 3)
        reason = parts[3].strip() if len(parts) > 3 else None

    target = await _get_member_safe(client, message.chat.id, user.id)
    if target and _is_admin_status(target.status):
        return await message.reply_text("I cannot ban an admin or the group owner.")

    delta = parse_time(time_arg)
    if not delta:
        return await message.reply_text("Invalid time format. Use s/m/h/d suffix.")

    until = dt.datetime.now(dt.timezone.utc) + delta
    try:
        await client.ban_chat_member(message.chat.id, user.id, until_date=until)
        await message.reply_text(
            _format_success(f"Ban for {time_arg}", message, user.id, user.first_name, reason),
            parse_mode=ParseMode.HTML,
        )
    except ChatAdminRequired:
        await message.reply_text("I need ban permissions.")
    except UserAdminInvalid:
        await message.reply_text("I cannot ban an admin.")
    except RPCError as e:
        await message.reply_text(f"Failed to ban: {html.escape(str(e))}")
