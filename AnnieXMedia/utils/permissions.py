# Authored By Certified Coders © 2025
import datetime as dt
import html
from typing import Tuple, Optional

from pyrogram import Client
from pyrogram.enums import ChatMemberStatus, ChatMembersFilter
from pyrogram.types import Message, User
from pyrogram.errors import RPCError

from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.logging import LOGGER


# ────────────────────────────────────────────────────────────
# tiny util
# ────────────────────────────────────────────────────────────
def mention(user_id: int, name: str) -> str:
    safe_name = html.escape(str(name or "User"))
    return f"<a href='tg://user?id={int(user_id)}'>{safe_name}</a>"


# ────────────────────────────────────────────────────────────
# string‑time parsing (10s / 5m / 2h / 3d)
# ────────────────────────────────────────────────────────────
def parse_time(time_str: str) -> Optional[dt.timedelta]:
    if not time_str or len(time_str) < 2:
        return None
    unit = time_str[-1].lower()
    if unit not in {"s", "m", "h", "d"}:
        return None
    try:
        value = int(time_str[:-1])
    except ValueError:
        return None
    if value <= 0:
        return None
    if unit == "s":
        delta = dt.timedelta(seconds=value)
    elif unit == "m":
        delta = dt.timedelta(minutes=value)
    elif unit == "h":
        delta = dt.timedelta(hours=value)
    elif unit == "d":
        if value > 366:
            return None
        delta = dt.timedelta(days=value)
    else:
        return None
    if delta > dt.timedelta(days=366):
        return None
    return delta


# ────────────────────────────────────────────────────────────
# User / reason / title extractors (reply, @user, or ID)
# ────────────────────────────────────────────────────────────
async def _resolve_user(client: Client, identifier: str | int) -> Optional[User]:
    try:
        target = int(identifier) if isinstance(identifier, str) and identifier.isascii() and identifier.isdigit() else identifier
        res = await client.get_users(target)
        return res[0] if isinstance(res, list) and res else res
    except Exception:
        return None


async def _extract_user_and_tail(
    message: Message, client: Client
) -> Tuple[Optional[int], Optional[str], Optional[str]]:
    raw_text = (message.text or message.caption or "").strip()
    replied = message.reply_to_message
    if replied and getattr(replied, "forum_topic_created", None):
        replied = None
    if replied:
        target_user = replied.from_user
        if not target_user:
            await message.reply_text("Cannot perform action on channel or anonymous message.")
            return None, None, None
        parts = raw_text.split(None, 1)
        tail = parts[1].strip() if len(parts) > 1 else None
    else:
        if len(message.command or []) < 2:
            await message.reply_text("Specify a user or reply to someone.")
            return None, None, None
        target_user = None
        for ent in (message.entities or []):
            if getattr(ent, "type", None) and ent.type.name == "TEXT_MENTION" and getattr(ent, "user", None):
                target_user = ent.user
                break
        if target_user is None:
            target_user = await _resolve_user(client, message.command[1])
        if not target_user:
            await message.reply_text("I can’t find that user.")
            return None, None, None
        parts = raw_text.split(None, 2)
        tail = parts[2].strip() if len(parts) > 2 else None

    return target_user.id, target_user.first_name, (tail or None)


async def extract_user_and_reason(
    message: Message, client: Client
) -> Tuple[Optional[int], Optional[str], Optional[str]]:
    """Return (user_id, first_name, reason) from reply or `/cmd @user|id [reason]`."""
    return await _extract_user_and_tail(message, client)


async def extract_user_and_title(
    message: Message, client: Client
) -> Tuple[Optional[int], Optional[str], Optional[str]]:
    """Return (user_id, first_name, title) for promote commands."""
    return await _extract_user_and_tail(message, client)


# ────────────────────────────────────────────────────────────
# Group owner / sudo helpers (used by mass_actions.py)
# ────────────────────────────────────────────────────────────
async def get_group_owner(client: Client, chat_id: int):
    try:
        async for member in client.get_chat_members(
            chat_id, filter=ChatMembersFilter.ADMINISTRATORS
        ):
            if member.status == ChatMemberStatus.OWNER:
                return member.user
    except Exception:
        return None
    return None


async def is_owner_or_sudoer(client: Client, chat_id: int, user_id: int):
    owner_user = await get_group_owner(client, chat_id)
    if user_id in SUDOERS:
        return True, owner_user
    if owner_user and user_id == owner_user.id:
        return True, owner_user
    return False, owner_user


# ────────────────────────────────────────────────────────────
# Generic permission check (bot or user)
# ────────────────────────────────────────────────────────────
async def user_has_permission(
    client: Client,
    chat_title: str,
    chat_id: int,
    user_id: int,
    permission: str,
    *,
    is_bot: bool = True,
) -> Tuple[bool, Optional[str]]:
    """
    Check a specific privilege on a user (or bot). Returns (has_perm, error_txt)
    """
    if not is_bot and user_id in SUDOERS:
        return True, None

    try:
        member = await client.get_chat_member(chat_id, user_id)
        if member.status == ChatMemberStatus.OWNER:
            has_perm = True
        else:
            flags = member.privileges
            has_perm = bool(getattr(flags, permission, False)) if flags else False
    except Exception as exc:  # noqa: BLE001
        LOGGER(__name__).warning("perm‑check failed: %s", exc)
        has_perm = False

    if not has_perm:
        who = "I" if is_bot else "You"
        txt = f"{who} don’t have the right <b>{html.escape(permission)}</b> in <b>{html.escape(str(chat_title or 'this chat'))}</b>."
        return False, txt
    return True, None
