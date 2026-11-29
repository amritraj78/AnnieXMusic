# Authored By Certified Coders © 2025
"""Shared assistant membership check & auto-invite helper for Mini App and auto-resume."""
import asyncio
from typing import Optional, Tuple

from pyrogram.enums import ChatMemberStatus
from pyrogram.errors import (
    ChatAdminRequired,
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
        await asyncio.sleep(2.0)
        return True, None
    except Exception as exc:
        return False, f"Failed to approve assistant join request ({type(exc).__name__})."


async def ensure_assistant_in_chat(chat_id: int) -> Tuple[bool, Optional[str]]:
    """Ensure the assigned assistant userbot is present (auto-inviting if missing)."""
    userbot = await get_assistant(chat_id)
    if not userbot or not getattr(userbot, "id", None):
        return False, "No assistant account is available right now."

    try:
        member = await app.get_chat_member(chat_id, userbot.id)
        if member.status in (ChatMemberStatus.BANNED, ChatMemberStatus.RESTRICTED):
            return False, (
                f"Assistant (@{getattr(userbot, 'username', None) or userbot.id}) is banned or "
                "restricted in that group. Please unban it first."
            )
        try:
            await userbot.resolve_peer(chat_id)
        except Exception:
            pass
        return True, None
    except ChatAdminRequired:
        return False, "Bot needs admin permission to invite its assistant to Voice Chat."
    except UserNotParticipant:
        pass
    except Exception:
        # Proceed to invite fallback if member probe failed transiently
        pass

    invitelink: Optional[str] = None
    try:
        target_chat = await app.get_chat(chat_id)
        if getattr(target_chat, "username", None):
            invitelink = str(target_chat.username)
            try:
                await userbot.resolve_peer(invitelink)
            except Exception:
                pass
    except Exception:
        pass

    if not invitelink:
        cached_link = _invite_links.get(chat_id)
        if isinstance(cached_link, str) and cached_link:
            invitelink = cached_link
        else:
            try:
                invitelink = await app.export_chat_invite_link(chat_id)
            except ChatAdminRequired:
                return False, "Make the bot an admin (with Invite Users permission) so assistant can join."
            except Exception as exc:
                return False, f"Failed to export invite link ({type(exc).__name__})."

    if invitelink and invitelink.startswith("https://t.me/+"):
        invitelink = invitelink.replace("https://t.me/+", "https://t.me/joinchat/", 1)

    try:
        await asyncio.sleep(0.5)
        await userbot.join_chat(invitelink)
    except UserAlreadyParticipant:
        pass
    except InviteHashExpired:
        _invite_links.pop(chat_id, None)
        try:
            invitelink = await app.export_chat_invite_link(chat_id)
            if invitelink and invitelink.startswith("https://t.me/+"):
                invitelink = invitelink.replace("https://t.me/+", "https://t.me/joinchat/", 1)
            await userbot.join_chat(invitelink)
        except UserAlreadyParticipant:
            pass
        except InviteRequestSent:
            ok_req, err_req = await _approve_join(chat_id, userbot.id)
            if not ok_req:
                return False, err_req
        except Exception as exc:
            return False, f"Assistant could not join chat ({type(exc).__name__})."
    except InviteRequestSent:
        ok_req, err_req = await _approve_join(chat_id, userbot.id)
        if not ok_req:
            return False, err_req
    except Exception as exc:
        return False, f"Assistant could not join group ({type(exc).__name__})."

    if invitelink:
        if len(_invite_links) > 2048:
            _invite_links.clear()
        _invite_links[chat_id] = invitelink

    try:
        await userbot.resolve_peer(chat_id)
    except Exception:
        pass

    return True, None
