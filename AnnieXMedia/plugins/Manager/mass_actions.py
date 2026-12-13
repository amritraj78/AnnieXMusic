# Authored By Certified Coders © 2025
"""
-------------------------------------------------------------------------
Mass/group administration commands with owner‑only confirmation:

• /kickall   – kick all non‑admin members  
• /banall    – ban all non‑admin members  
• /unbanall  – unban all previously banned members  
• /muteall   – mute all non‑admin members  
• /unmuteall – unmute all non‑admin members  
• /unpinall  – unpin all messages  

Only the group owner or sudoers can run these.  
Each command asks for a Yes/No confirmation via inline buttons.
-------------------------------------------------------------------------
"""

import asyncio
import html

from pyrogram import filters, Client
from pyrogram.errors import FloodWait
from pyrogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    CallbackQuery, Message, ChatPermissions
)
from pyrogram.enums import ChatMemberStatus, ChatMembersFilter, ParseMode

from AnnieXMedia import app
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.permissions import get_group_owner, mention
from AnnieXMedia.utils.security import redact_secrets
from config import OWNER_ID

MASS_CMDS = ["kickall", "banall", "unbanall", "muteall", "unmuteall", "unpinall"]
_active_mass_chats: set[int] = set()


async def _is_strict_group_owner(client: Client, chat_id: int, uid: int):
    owner_user = await get_group_owner(client, chat_id)
    if uid == OWNER_ID:
        return True, owner_user
    if owner_user and uid == owner_user.id:
        return True, owner_user
    return False, owner_user


def _confirmation_keyboard(cmd: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Yes", callback_data=f"{cmd}_yes"),
         InlineKeyboardButton("No",  callback_data=f"{cmd}_no")]
    ])


@app.on_message(filters.command(MASS_CMDS) & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def ask_mass_confirm(client: Client, message: Message):
    if not message.from_user:
        return await message.reply_text("❌ Channel / anonymous messages cannot execute mass actions.")

    cmd = message.command[0]
    ok, owner = await _is_strict_group_owner(client, message.chat.id, message.from_user.id)
    if not ok:
        owner_m = mention(owner.id, owner.first_name) if owner else "the group owner"
        return await message.reply_text(
            f"❌ Only {owner_m} may run “{cmd}”.",
            parse_mode=ParseMode.HTML,
        )

    await message.reply_text(
        f"⚠️ {message.from_user.mention}, confirm <code>{html.escape(cmd)}</code> for this group?",
        parse_mode=ParseMode.HTML,
        reply_markup=_confirmation_keyboard(cmd)
    )


@app.on_callback_query(filters.regex(rf"^({'|'.join(MASS_CMDS)})_(yes|no)$"))
@capture_callback_err
async def handle_mass_confirm(client: Client, callback: CallbackQuery):
    if not callback.from_user or not callback.message:
        return await callback.answer("Action not allowed.", show_alert=True)

    data = callback.data
    cmd, answer = data.split("_", 1)
    chat_id = callback.message.chat.id
    uid = callback.from_user.id

    ok, _owner = await _is_strict_group_owner(client, chat_id, uid)
    if not ok:
        return await callback.answer("Only the group owner can confirm.", show_alert=True)

    if answer == "no":
        await callback.answer("Cancelled.")
        return await callback.message.edit(f"❌ `{cmd}` canceled.")

    if chat_id in _active_mass_chats:
        return await callback.answer("A mass action is already running in this chat.", show_alert=True)

    try:
        bot_member = await client.get_chat_member(chat_id, client.me.id)
    except Exception:
        return await callback.message.edit("❌ Could not get my chat member status.")

    priv = getattr(bot_member, "privileges", None)
    if not priv:
        return await callback.message.edit("❌ I am not an admin in this chat.")
    needed = {
        "kickall":   priv.can_restrict_members,
        "banall":    priv.can_restrict_members,
        "unbanall":  priv.can_restrict_members,
        "muteall":   priv.can_restrict_members,
        "unmuteall": priv.can_restrict_members,
        "unpinall":  priv.can_pin_messages,
    }
    if not needed.get(cmd, False):
        return await callback.message.edit("❌ I lack necessary permissions.")

    await callback.answer(f"Starting {cmd}...")
    await callback.message.edit(f"⏳ `{cmd}` in progress…")
    _active_mass_chats.add(chat_id)

    async def _run_job():
        try:
            if cmd == "kickall":
                await _do_kickall(client, chat_id)
            elif cmd == "banall":
                await _do_banall(client, chat_id)
            elif cmd == "unbanall":
                await _do_unbanall(client, chat_id)
            elif cmd == "muteall":
                await _do_muteall(client, chat_id)
            elif cmd == "unmuteall":
                await _do_unmuteall(client, chat_id)
            elif cmd == "unpinall":
                await _do_unpinall(client, chat_id)

            await callback.message.edit(f"✅ `{cmd}` completed.")
        except Exception as e:
            try:
                await callback.message.edit(
                    f"❌ Error during <code>{html.escape(cmd)}</code>:\n"
                    f"<code>{html.escape(redact_secrets(str(e)))}</code>",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass
        finally:
            _active_mass_chats.discard(chat_id)

    spawn_task(_run_job(), name=f"mass_{cmd}")


# ─────────────────────────────────────────────────────
# Implementations
# ─────────────────────────────────────────────────────
async def _do_kickall(client, chat_id: int):
    kicked, errors = 0, 0
    me_id = client.me.id if getattr(client, "me", None) else None
    async for m in client.get_chat_members(chat_id):
        if (
            not m.user
            or m.user.is_bot
            or m.user.id == me_id
            or m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
        ):
            continue
        try:
            await client.ban_chat_member(chat_id, m.user.id)
            await asyncio.sleep(0.1)
            await client.unban_chat_member(chat_id, m.user.id)
            kicked += 1
        except FloodWait as fw:
            if fw.value > 60:
                errors += 1
                break
            await asyncio.sleep(min(int(fw.value), 60) + 1)
        except Exception:
            errors += 1
        await asyncio.sleep(0.05)
    await client.send_message(chat_id, f"Kicked: {kicked}\nFailures: {errors}")


async def _do_banall(client, chat_id: int):
    banned, errors = 0, 0
    me_id = client.me.id if getattr(client, "me", None) else None
    async for m in client.get_chat_members(chat_id):
        if (
            not m.user
            or m.user.is_bot
            or m.user.id == me_id
            or m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
        ):
            continue
        try:
            await client.ban_chat_member(chat_id, m.user.id)
            banned += 1
        except FloodWait as fw:
            if fw.value > 60:
                errors += 1
                break
            await asyncio.sleep(min(int(fw.value), 60) + 1)
        except Exception:
            errors += 1
        await asyncio.sleep(0.05)
    await client.send_message(chat_id, f"Banned: {banned}\nFailures: {errors}")



async def _do_unbanall(client, chat_id: int):
    unbanned, errors = 0, 0
    async for m in client.get_chat_members(chat_id, filter=ChatMembersFilter.BANNED):
        if not m.user:
            continue
        try:
            await client.unban_chat_member(chat_id, m.user.id)
            unbanned += 1
        except FloodWait as fw:
            if fw.value > 60:
                errors += 1
                break
            await asyncio.sleep(min(int(fw.value), 60) + 1)
        except Exception:
            errors += 1
        await asyncio.sleep(0.05)
    await client.send_message(chat_id, f"Unbanned: {unbanned}\nFailures: {errors}")


async def _do_muteall(client, chat_id: int):
    muted, errors = 0, 0
    perms = ChatPermissions()
    me_id = client.me.id if getattr(client, "me", None) else None
    async for m in client.get_chat_members(chat_id):
        if (
            not m.user
            or m.user.is_bot
            or m.user.id == me_id
            or m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
        ):
            continue
        if (
            m.status == ChatMemberStatus.RESTRICTED
            and getattr(m.permissions, "can_send_messages", None) is False
        ):
            continue
        try:
            await client.restrict_chat_member(chat_id, m.user.id, perms)
            muted += 1
        except FloodWait as fw:
            if fw.value > 60:
                errors += 1
                break
            await asyncio.sleep(min(int(fw.value), 60) + 1)
        except Exception:
            errors += 1
        await asyncio.sleep(0.05)
    await client.send_message(chat_id, f"Muted: {muted}\nFailures: {errors}")


async def _do_unmuteall(client, chat_id: int):
    unmuted, errors = 0, 0
    perms = ChatPermissions(
        can_send_messages=True,
        can_send_media_messages=True,
        can_send_polls=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
        can_invite_users=True,
    )
    async for m in client.get_chat_members(chat_id, filter=ChatMembersFilter.RESTRICTED):
        if not m.user or m.user.is_bot or m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            continue
        try:
            await client.restrict_chat_member(chat_id, m.user.id, perms)
            unmuted += 1
        except FloodWait as fw:
            if fw.value > 60:
                errors += 1
                break
            await asyncio.sleep(min(int(fw.value), 60) + 1)
        except Exception:
            errors += 1
        await asyncio.sleep(0.05)
    await client.send_message(chat_id, f"Unmuted: {unmuted}\nFailures: {errors}")


async def _do_unpinall(client, chat_id: int):
    try:
        await client.unpin_all_chat_messages(chat_id)
        await client.send_message(chat_id, "Unpinned all messages.")
    except Exception as e:
        await client.send_message(
            chat_id,
            f"Failed to unpin messages:\n<code>{html.escape(redact_secrets(str(e)))}</code>",
            parse_mode=ParseMode.HTML,
        )
