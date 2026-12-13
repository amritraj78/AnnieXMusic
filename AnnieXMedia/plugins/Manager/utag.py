# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.errors import (
    ChannelPrivate,
    ChatAdminRequired,
    ChatWriteForbidden,
    FloodWait,
    UserNotParticipant,
)
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.admin_filters import admin_filter
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

spam_chats: set[int] = set()
_utag_tasks: dict[int, asyncio.Task] = {}
_stopped_manually: set[int] = set()


async def _run_utag(client: Client, message: Message, replied, text: str):
    chat_id = message.chat.id
    usernum, usertxt, total_tagged = 0, "", 0
    safe_text = html.escape(text) if text else ""

    try:
        async for member in client.get_chat_members(chat_id):
            if chat_id not in spam_chats:
                break

            if not member.user or member.user.is_bot:
                continue

            usernum += 1
            total_tagged += 1
            safe_name = html.escape((member.user.first_name or "User").strip() or "User")
            usertxt += f'⊚ <a href="tg://user?id={member.user.id}">{safe_name}</a>\n'

            if usernum == 5:
                batch_body = (
                    f"{safe_text}\n{usertxt}\n📢 ᴛᴀɢɢɪɴɢ {total_tagged} ᴜsᴇʀs ᴅᴏɴᴇ..."
                    if safe_text
                    else f"{usertxt}\n📢 ᴛᴀɢɢɪɴɢ {total_tagged} ᴜsᴇʀs ᴅᴏɴᴇ..."
                )
                try:
                    target = replied or message
                    await target.reply_text(
                        batch_body,
                        parse_mode=ParseMode.HTML,
                        disable_web_page_preview=True,
                    )
                except FloodWait as e:
                    await asyncio.sleep(min(int(e.value), 60))
                except asyncio.CancelledError:
                    raise
                except (ChannelPrivate, ChatAdminRequired, ChatWriteForbidden):
                    break
                except Exception as e:
                    LOGGER(__name__).debug("utag batch reply failed in %s: %s", chat_id, e)
                    try:
                        await client.send_message(
                            chat_id,
                            batch_body,
                            parse_mode=ParseMode.HTML,
                            disable_web_page_preview=True,
                        )
                    except FloodWait as fw:
                        await asyncio.sleep(min(int(fw.value), 60))
                    except (ChannelPrivate, ChatAdminRequired, ChatWriteForbidden):
                        break
                    except Exception:
                        pass

                await asyncio.sleep(3)
                usernum, usertxt = 0, ""

        if usertxt and chat_id in spam_chats:
            batch_body = (
                f"{safe_text}\n{usertxt}\n📢 ᴛᴀɢɢɪɴɢ {total_tagged} ᴜsᴇʀs ᴅᴏɴᴇ..."
                if safe_text
                else f"{usertxt}\n📢 ᴛᴀɢɢɪɴɢ {total_tagged} ᴜsᴇʀs ᴅᴏɴᴇ..."
            )
            try:
                target = replied or message
                await target.reply_text(
                    batch_body,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
            except FloodWait as e:
                await asyncio.sleep(min(int(e.value), 60))
            except Exception as e:
                LOGGER(__name__).debug("utag final reply failed in %s: %s", chat_id, e)
                try:
                    await client.send_message(
                        chat_id,
                        batch_body,
                        parse_mode=ParseMode.HTML,
                        disable_web_page_preview=True,
                    )
                except Exception:
                    pass

        if chat_id not in _stopped_manually:
            try:
                await message.reply(
                    f"✅ <b>ᴛᴀɢɢɪɴɢ ᴄᴏᴍᴘʟᴇᴛᴇᴅ. ᴛᴏᴛᴀʟ:</b> <code>{total_tagged}</code> <b>ᴜsᴇʀs.</b>",
                    parse_mode=ParseMode.HTML,
                )
            except Exception:
                pass
    except asyncio.CancelledError:
        pass
    finally:
        if _utag_tasks.get(chat_id) is asyncio.current_task():
            _stopped_manually.discard(chat_id)
            spam_chats.discard(chat_id)
            _utag_tasks.pop(chat_id, None)


@app.on_message(
    filters.command(["utag", "all", "mention"])
    & filters.group
    & admin_filter
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def tag_all_users(client: Client, message: Message):
    chat_id = message.chat.id
    if chat_id in spam_chats:
        return await message.reply(
            "⚠️ <b>ᴀ ᴛᴀɢɢɪɴɢ sᴇssɪᴏɴ ɪs ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ. ᴜsᴇ /cancel ᴏʀ /ustop ᴛᴏ sᴛᴏᴘ ɪᴛ.</b>",
            parse_mode=ParseMode.HTML,
        )

    replied = (
        message.reply_to_message
        if message.reply_to_message and not getattr(message.reply_to_message, "forum_topic_created", None)
        else None
    )
    parts = (message.text or message.caption or "").split(None, 1)
    text = parts[1][:2000] if len(parts) > 1 else ""

    if not replied and not text:
        return await message.reply(
            "<b>ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ ᴏʀ ɢɪᴠᴇ sᴏᴍᴇ ᴛᴇxᴛ ᴛᴏ ᴛᴀɢ ᴀʟʟ.</b>",
            parse_mode=ParseMode.HTML,
        )

    _stopped_manually.discard(chat_id)
    spam_chats.add(chat_id)
    _utag_tasks[chat_id] = spawn_task(
        _run_utag(client, message, replied, text),
        name=f"utag_{chat_id}",
    )


@app.on_message(
    filters.command(["cancel", "ustop"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cancel_spam(client: Client, message: Message):
    chat_id = message.chat.id

    if chat_id not in spam_chats:
        return await message.reply(
            "<b>ɪ'ᴍ ɴᴏᴛ ᴛᴀɢɢɪɴɢ ᴀɴʏᴏɴᴇ ʀɪɢʜᴛ ɴᴏᴡ.</b>",
            parse_mode=ParseMode.HTML,
        )

    if not message.from_user:
        if message.sender_chat and message.sender_chat.id == chat_id:
            _stopped_manually.add(chat_id)
            spam_chats.discard(chat_id)
            task = _utag_tasks.get(chat_id)
            if task and not task.done():
                task.cancel()
            return await message.reply(
                "<b>🚫 ᴛᴀɢɢɪɴɢ ᴄᴀɴᴄᴇʟʟᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ.</b>",
                parse_mode=ParseMode.HTML,
            )
        return await message.reply(
            "<b>ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴄᴀɴᴄᴇʟ ᴛᴀɢɢɪɴɢ.</b>",
            parse_mode=ParseMode.HTML,
        )

    try:
        member = await client.get_chat_member(chat_id, message.from_user.id)
        if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            return await message.reply(
                "<b>ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴄᴀɴᴄᴇʟ ᴛᴀɢɢɪɴɢ.</b>",
                parse_mode=ParseMode.HTML,
            )
    except UserNotParticipant:
        return await message.reply(
            "<b>ʏᴏᴜ ᴀʀᴇ ɴᴏᴛ ᴀ ᴘᴀʀᴛɪᴄɪᴘᴀɴᴛ ᴏғ ᴛʜɪs ᴄʜᴀᴛ.</b>",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        return await message.reply(
            "<b>ᴇʀʀᴏʀ ᴄʜᴇᴄᴋɪɴɢ ᴀᴅᴍɪɴ sᴛᴀᴛᴜs.</b>",
            parse_mode=ParseMode.HTML,
        )

    _stopped_manually.add(chat_id)
    spam_chats.discard(chat_id)
    task = _utag_tasks.get(chat_id)
    if task and not task.done():
        task.cancel()
    return await message.reply(
        "<b>🚫 ᴛᴀɢɢɪɴɢ ᴄᴀɴᴄᴇʟʟᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ.</b>",
        parse_mode=ParseMode.HTML,
    )
