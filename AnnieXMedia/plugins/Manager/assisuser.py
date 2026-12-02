# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import ChatJoinRequest
from pyrogram.errors import (
    ChatAdminRequired,
    UserAlreadyParticipant,
    UserNotParticipant,
    ChannelPrivate,
    FloodWait,
    PeerIdInvalid,
    ChatWriteForbidden,
    RPCError,
)
from AnnieXMedia import app
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.admin_filters import dev_filter, admin_filter, sudo_filter
from AnnieXMedia.utils.database import get_active_chats, get_assistant, is_247
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS
import config

ACTIVE_STATUSES = {
    ChatMemberStatus.OWNER,
    ChatMemberStatus.ADMINISTRATOR,
    ChatMemberStatus.MEMBER,
    ChatMemberStatus.RESTRICTED,
}

async def _is_participant(client, chat_id: int, user_id: int) -> bool:
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in ACTIVE_STATUSES
    except (UserNotParticipant, PeerIdInvalid):
        return False
    except Exception:
        return False

async def join_userbot(app, chat_id: int, chat_username: str = None) -> str:
    userbot = await get_assistant(chat_id)
    if not userbot or not getattr(userbot, "id", None):
        return "<b>❌ Assistant client is not configured or online yet.</b>"
    try:
        member = await app.get_chat_member(chat_id, userbot.id)
        if member.status == ChatMemberStatus.BANNED:
            try:
                await app.unban_chat_member(chat_id, userbot.id)
                member = await app.get_chat_member(chat_id, userbot.id)
            except ChatAdminRequired:
                return "<b>❌ I need unban permission to add the assistant.</b>"
        if member.status in ACTIVE_STATUSES:
            return "<b>🤖 Assistant is already in the chat.</b>"
    except (UserNotParticipant, PeerIdInvalid):
        pass
    except RPCError as e:
        return f"<b>❌ Failed to check assistant status:</b> <code>{html.escape(str(e))}</code>"

    invite = None
    if chat_username:
        invite = chat_username if chat_username.startswith("@") else f"@{chat_username}"
    else:
        try:
            link = await app.create_chat_invite_link(chat_id)
            invite = getattr(link, "invite_link", None)
        except ChatAdminRequired:
            return "<b>❌ I need permission to create invite links or a public @username to add the assistant.</b>"
        except RPCError as e:
            return f"<b>❌ Failed to create invite link:</b> <code>{html.escape(str(e))}</code>"

    if not invite:
        return "<b>❌ Could not resolve a valid invite link for this chat.</b>"

    max_retries = 3
    for attempt in range(max_retries):
        try:
            await userbot.join_chat(invite)
            return "<b>✅ Assistant joined successfully.</b>"
        except UserAlreadyParticipant:
            return "<b>🤖 Assistant is already a participant.</b>"
        except FloodWait as e:
            if attempt == max_retries - 1:
                return "<b>❌ Failed to add assistant after retries:</b> Flood wait exceeded."
            await asyncio.sleep(min(int(e.value), 60))
        except Exception as e:
            if chat_username and attempt == 0:
                try:
                    link = await app.create_chat_invite_link(chat_id)
                    if getattr(link, "invite_link", None):
                        invite = link.invite_link
                        continue
                except Exception:
                    pass
            return f"<b>❌ Failed to add assistant:</b> <code>{html.escape(str(e))}</code>"
    return "<b>❌ Failed to add assistant.</b>"


@app.on_chat_join_request()
async def approve_join_request(client, chat_join_request: ChatJoinRequest):
    if not chat_join_request or not chat_join_request.chat or not chat_join_request.from_user:
        return
    userbot = await get_assistant(chat_join_request.chat.id)
    if not userbot or not getattr(userbot, "id", None):
        return
    if chat_join_request.from_user.id != userbot.id:
        return

    chat_id = chat_join_request.chat.id
    try:
        if await _is_participant(client, chat_id, userbot.id):
            return

        max_retries = 3
        for attempt in range(max_retries):
            try:
                await client.approve_chat_join_request(chat_id, userbot.id)
                break
            except UserAlreadyParticipant:
                return
            except FloodWait as e:
                if attempt == max_retries - 1:
                    return
                await asyncio.sleep(min(int(e.value), 60))
            except (ChatAdminRequired, PeerIdInvalid):
                return

        try:
            await client.send_message(
                chat_id,
                "<b>✅ Assistant has been approved and joined the chat.</b>",
                parse_mode=ParseMode.HTML,
            )
        except ChatWriteForbidden:
            pass
    except Exception as e:
        LOGGER(__name__).debug("approve_join_request failed in %s: %s", chat_id, e)


@app.on_message(
    filters.command(["userbotjoin", "assistantjoin"], prefixes=[".", "/"])
    & filters.group
    & (admin_filter | sudo_filter)
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def join_group(app, message):
    chat_id = message.chat.id
    status_message = await message.reply(
        "<b>⏳ Please wait, inviting assistant...</b>",
        parse_mode=ParseMode.HTML,
    )
    try:
        me = await app.get_me()
        chat_member = await app.get_chat_member(chat_id, me.id)
        if chat_member.status not in (
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        ):
            await status_message.edit_text(
                "<b>❌ I need to be admin to invite the assistant.</b>",
                parse_mode=ParseMode.HTML,
            )
            return
    except ChatAdminRequired:
        await status_message.edit_text(
            "<b>❌ I don't have permission to check admin status in this chat.</b>",
            parse_mode=ParseMode.HTML,
        )
        return
    except Exception as e:
        await status_message.edit_text(
            f"<b>❌ Failed to verify permissions:</b> <code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    chat_username = message.chat.username or None
    response = await join_userbot(app, chat_id, chat_username)
    try:
        await status_message.edit_text(response, parse_mode=ParseMode.HTML)
    except ChatWriteForbidden:
        pass


@app.on_message(
    filters.command("userbotleave", prefixes=[".", "/"])
    & filters.group
    & (admin_filter | sudo_filter)
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def leave_one(app, message):
    chat_id = message.chat.id
    try:
        userbot = await get_assistant(chat_id)
        if not userbot or not getattr(userbot, "id", None):
            return await message.reply(
                "<b>❌ Assistant client not configured.</b>",
                parse_mode=ParseMode.HTML,
            )
        try:
            member = await userbot.get_chat_member(chat_id, userbot.id)
            if member.status not in ACTIVE_STATUSES:
                await message.reply(
                    "<b>🤖 Assistant is not currently in this chat.</b>",
                    parse_mode=ParseMode.HTML,
                )
                return
        except UserNotParticipant:
            await message.reply(
                "<b>🤖 Assistant is not currently in this chat.</b>",
                parse_mode=ParseMode.HTML,
            )
            return

        max_retries = 3
        for attempt in range(max_retries):
            try:
                await userbot.leave_chat(chat_id)
                try:
                    await app.send_message(
                        chat_id,
                        "<b>✅ Assistant has left this chat.</b>",
                        parse_mode=ParseMode.HTML,
                    )
                except ChatWriteForbidden:
                    pass
                return
            except FloodWait as e:
                if attempt == max_retries - 1:
                    await message.reply(
                        "<b>❌ Failed to leave after retries: Flood wait exceeded.</b>",
                        parse_mode=ParseMode.HTML,
                    )
                    return
                await asyncio.sleep(min(int(e.value), 60))
            except ChannelPrivate:
                await message.reply(
                    "<b>❌ Error: This chat is not accessible or has been deleted.</b>",
                    parse_mode=ParseMode.HTML,
                )
                return
            except Exception as e:
                await message.reply(
                    f"<b>❌ Failed to remove assistant:</b> <code>{html.escape(str(e))}</code>",
                    parse_mode=ParseMode.HTML,
                )
                return
    except Exception as e:
        await message.reply(
            f"<b>❌ Unexpected error:</b> <code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(
    filters.command("leaveall", prefixes=["."])
    & dev_filter
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def leave_all(app, message):
    left = 0
    failed = 0
    status_message = await message.reply(
        "🔄 <b>Assistant is leaving all chats...</b>",
        parse_mode=ParseMode.HTML,
    )
    try:
        userbot = await get_assistant(message.chat.id)
        if not userbot or not getattr(userbot, "id", None):
            return await status_message.edit_text(
                "❌ <b>Assistant client not configured.</b>",
                parse_mode=ParseMode.HTML,
            )
        active_vc_chats = set(await get_active_chats())
        async for dialog in userbot.get_dialogs():
            chat = getattr(dialog, "chat", None)
            if not chat:
                continue
            if chat.type not in (
                ChatType.GROUP,
                ChatType.SUPERGROUP,
                ChatType.FORUM,
                ChatType.CHANNEL,
            ):
                continue
            cid = chat.id
            if cid in (config.LOGGER_ID, -1004478038866) or cid in active_vc_chats or await is_247(cid):
                continue
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    await userbot.leave_chat(cid)
                    left += 1
                    break
                except FloodWait as e:
                    if attempt == max_retries - 1:
                        failed += 1
                        break
                    await asyncio.sleep(min(int(e.value), 60))
                except Exception:
                    failed += 1
                    break

            if (left + failed) == 1 or (left + failed) % 10 == 0:
                try:
                    await status_message.edit_text(
                        f"<b>Leaving chats...</b>\n✅ Left: <code>{left}</code>\n❌ Failed: <code>{failed}</code>",
                        parse_mode=ParseMode.HTML,
                    )
                except Exception:
                    pass
            await asyncio.sleep(0.5)
    except FloodWait as e:
        await asyncio.sleep(min(int(e.value), 60))
    except Exception as e:
        LOGGER(__name__).warning("leave_all encountered error: %s", e)
    finally:
        try:
            await app.send_message(
                message.chat.id,
                f"<b>✅ Left from:</b> <code>{left}</code> chats.\n<b>❌ Failed in:</b> <code>{failed}</code> chats.",
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass
