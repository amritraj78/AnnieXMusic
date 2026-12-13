# Authored By Certified Coders © 2025
"""Shared assistant membership check & auto-invite helper for Mini App and auto-resume."""
import asyncio
import contextlib
from typing import Optional, Tuple

from pyrogram.enums import ChatMemberStatus
from pyrogram.errors import (
    ChatAdminRequired,
    FloodWait,
    InviteHashExpired,
    InviteRequestSent,
    UserAlreadyParticipant,
    UserNotParticipant,
)

from AnnieXMedia import app
from AnnieXMedia.utils.database import get_assistant

_invite_links: dict[int, str] = {}


async def _approve_join(chat_id: int, user_id: int) -> Tuple[bool, Optional[str]]:
    try:
        await app.approve_chat_join_request(chat_id, user_id)
        await asyncio.sleep(0.35)
        return True, None
    except Exception as exc:
        return False, f"Failed to approve assistant join request ({type(exc).__name__})."


async def _ensure_ub_connected(userbot) -> None:
    if not getattr(userbot, "is_connected", False):
        with contextlib.suppress(Exception):
            if not getattr(userbot, "is_initialized", False):
                await asyncio.wait_for(userbot.start(), timeout=15.0)
            else:
                await asyncio.wait_for(userbot.connect(), timeout=12.0)
    if getattr(userbot, "is_connected", False) and not getattr(userbot, "id", None):
        with contextlib.suppress(Exception):
            me = await asyncio.wait_for(userbot.get_me(), timeout=10.0)
            if me:
                userbot.id = me.id
                userbot.name = f"{me.first_name or ''} {me.last_name or ''}".strip() or "Assistant"
                userbot.username = getattr(me, "username", None)


def _assistant_slot_index(userbot) -> Optional[int]:
    from AnnieXMedia import userbot as ub_mgr

    for idx, attr in enumerate(("one", "two", "three", "four", "five"), 1):
        if getattr(ub_mgr, attr, None) is userbot:
            return idx
    return None


async def ensure_assistant_in_chat(chat_id: int, _allow_failover: bool = True) -> Tuple[bool, Optional[str]]:
    """Ensure the assigned assistant userbot is present (auto-unbanning, switching, or inviting if needed)."""
    userbot = await get_assistant(chat_id)
    if userbot is None:
        return False, "No assistant account is available right now."
    if not getattr(userbot, "id", None):
        await _ensure_ub_connected(userbot)
    if not getattr(userbot, "id", None):
        return False, "No assistant account is available right now."

    try:
        member = await app.get_chat_member(chat_id, userbot.id)
        is_non_member = member.status == ChatMemberStatus.LEFT or (
            member.status == ChatMemberStatus.RESTRICTED
            and getattr(member, "is_member", True) is False
        )
        if member.status == ChatMemberStatus.BANNED:
            unbanned = False
            with contextlib.suppress(Exception):
                await app.unban_chat_member(chat_id, userbot.id)
                unbanned = True
            if not unbanned and _allow_failover:
                from AnnieXMedia.utils.database import _healthy_assistant_slots, set_calls_assistant

                cur_slot = _assistant_slot_index(userbot)
                if len(_healthy_assistant_slots(exclude_slot=cur_slot)) >= 1:
                    await set_calls_assistant(chat_id, exclude_slot=cur_slot)
                    other = await get_assistant(chat_id)
                    if other is not None and getattr(other, "id", None) != userbot.id:
                        return await ensure_assistant_in_chat(chat_id, _allow_failover=False)
            if not unbanned:
                return False, (
                    f"Assistant (@{getattr(userbot, 'username', None) or userbot.id}) is banned or "
                    "restricted in that group. Please unban it first."
                )
            is_non_member = True

        if not is_non_member:
            await _ensure_ub_connected(userbot)
            with contextlib.suppress(Exception):
                await userbot.resolve_peer(chat_id)
            return True, None
    except ChatAdminRequired:
        return False, "Bot needs admin permission to invite its assistant to Voice Chat."
    except UserNotParticipant:
        pass
    except Exception:
        # Proceed to invite fallback if member probe failed transiently
        pass

    await _ensure_ub_connected(userbot)
    invitelink: Optional[str] = None
    used_cached = False
    try:
        target_chat = await app.get_chat(chat_id)
        if getattr(target_chat, "username", None):
            invitelink = str(target_chat.username)
            with contextlib.suppress(Exception):
                await userbot.resolve_peer(invitelink)
    except Exception:
        pass

    if not invitelink:
        cached_link = _invite_links.get(chat_id)
        if isinstance(cached_link, str) and cached_link:
            invitelink = cached_link
            used_cached = True
        else:
            try:
                invitelink = await app.export_chat_invite_link(chat_id)
            except ChatAdminRequired:
                return False, "Make the bot an admin (with Invite Users permission) so assistant can join."
            except Exception as exc:
                return False, f"Failed to export invite link ({type(exc).__name__})."

    if invitelink and invitelink.startswith("https://t.me/+"):
        invitelink = invitelink.replace("https://t.me/+", "https://t.me/joinchat/", 1)
    if not invitelink:
        return False, "Could not obtain a valid invite link for this group."

    for attempt in range(2):
        try:
            await userbot.join_chat(invitelink)
            break
        except UserAlreadyParticipant:
            break
        except InviteRequestSent:
            ok_req, err_req = await _approve_join(chat_id, userbot.id)
            if not ok_req:
                return False, err_req
            break
        except FloodWait as fw:
            wait_s = int(getattr(fw, "value", 0) or 0)
            if attempt == 0 and wait_s <= 8:
                await asyncio.sleep(max(wait_s, 1) + 0.5)
                continue
            return False, f"Rate limited while joining group ({wait_s}s)."
        except Exception as exc:
            _invite_links.pop(chat_id, None)
            if attempt == 0 and (isinstance(exc, InviteHashExpired) or used_cached or "INVITE_HASH" in type(exc).__name__.upper()):
                used_cached = False
                try:
                    invitelink = await app.export_chat_invite_link(chat_id)
                    if invitelink and invitelink.startswith("https://t.me/+"):
                        invitelink = invitelink.replace("https://t.me/+", "https://t.me/joinchat/", 1)
                    continue
                except Exception as refresh_exc:
                    return False, f"Assistant could not join chat ({type(refresh_exc).__name__})."
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.self_heal import report_and_heal_error

                report_and_heal_error(exc, source="assistant_join", chat_id=chat_id)
            return False, f"Assistant could not join chat ({type(exc).__name__})."

    if invitelink:
        if len(_invite_links) > 2048:
            _invite_links.clear()
        _invite_links[chat_id] = invitelink

    with contextlib.suppress(Exception):
        await userbot.resolve_peer(chat_id)

    return True, None
