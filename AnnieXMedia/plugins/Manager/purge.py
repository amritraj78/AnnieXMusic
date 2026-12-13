# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
from pyrogram import Client, filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.errors import MessageDeleteForbidden, RPCError, FloodWait
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.utils.decorator import admin_required, bot_can_del
from AnnieXMedia.utils.errors import capture_err

_ALLOWED_PURGE_CHATS = (ChatType.SUPERGROUP, ChatType.FORUM)
_MAX_PURGE_RANGE = 2000


async def _run_purge_range(app: Client, msg: Message, silent: bool = False):
    start_id = msg.reply_to_message.id
    end_id = msg.id
    if start_id >= end_id:
        return await msg.reply("<b>ʀᴇᴘʟʏ ᴛᴏ ᴀɴ ᴏʟᴅᴇʀ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴘᴜʀɢᴇ.</b>", parse_mode=ParseMode.HTML)

    total = end_id - start_id
    if total > _MAX_PURGE_RANGE:
        return await msg.reply(
            f"<b>ᴄᴀɴɴᴏᴛ ᴘᴜʀɢᴇ ᴍᴏʀᴇ ᴛʜᴀɴ <code>{_MAX_PURGE_RANGE}</code> ᴍᴇꜱꜱᴀɢᴇꜱ ᴀᴛ ᴏɴᴄᴇ (ʀᴇǫᴜᴇꜱᴛᴇᴅ <code>{total}</code>).</b>",
            parse_mode=ParseMode.HTML,
        )

    try:
        for batch_start in range(start_id, end_id, 100):
            plist = list(range(batch_start, min(batch_start + 100, end_id)))
            try:
                await app.delete_messages(chat_id=msg.chat.id, message_ids=plist, revoke=True)
                await asyncio.sleep(0.5)
            except FloodWait as e:
                await asyncio.sleep(min(int(e.value), 60))
                await app.delete_messages(chat_id=msg.chat.id, message_ids=plist, revoke=True)
        with contextlib.suppress(Exception):
            await msg.delete()
        if not silent:
            confirm = await app.send_message(chat_id=msg.chat.id, text=f"✅ | <b>ᴅᴇʟᴇᴛᴇᴅ <code>{total}</code> ᴍᴇꜱꜱᴀɢᴇꜱ.</b>", parse_mode=ParseMode.HTML)
            await asyncio.sleep(3)
            with contextlib.suppress(Exception):
                await confirm.delete()
    except MessageDeleteForbidden:
        await msg.reply("<b>ɪ ᴄᴀɴ'ᴛ ᴅᴇʟᴇᴛᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ɪɴ ᴛʜɪꜱ ᴄʜᴀᴛ. ᴍᴀʏ ʙᴇ ᴛᴏᴏ ᴏʟᴅ ᴏʀ ɴᴏ ʀɪɢʜᴛꜱ.</b>", parse_mode=ParseMode.HTML)
    except RPCError as e:
        await msg.reply(
            f"<b>ᴇʀʀᴏʀ ᴏᴄᴄᴜʀʀᴇᴅ:</b>\n<code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(filters.command("purge") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@bot_can_del
@admin_required("can_delete_messages")
async def purge(app: Client, msg: Message):
    if msg.chat.type not in _ALLOWED_PURGE_CHATS:
        return await msg.reply("<b>ɪ ᴄᴀɴ'ᴛ ᴘᴜʀɢᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ɪɴ ᴀ ʙᴀꜱɪᴄ ɢʀᴏᴜᴘ. ᴘʟᴇᴀꜱᴇ ᴄᴏɴᴠᴇʀᴛ ɪᴛ ᴛᴏ ᴀ ꜱᴜᴘᴇʀɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)

    replied = msg.reply_to_message
    if not replied or getattr(replied, "forum_topic_created", None):
        return await msg.reply("<b>ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ꜱᴛᴀʀᴛ ᴘᴜʀɢᴇ!</b>", parse_mode=ParseMode.HTML)

    await _run_purge_range(app, msg, silent=False)


@app.on_message(filters.command("spurge") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@bot_can_del
@admin_required("can_delete_messages")
async def spurge(app: Client, msg: Message):
    if msg.chat.type not in _ALLOWED_PURGE_CHATS:
        return await msg.reply("<b>ɪ ᴄᴀɴ'ᴛ ᴘᴜʀɢᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ɪɴ ᴀ ʙᴀꜱɪᴄ ɢʀᴏᴜᴘ. ᴘʟᴇᴀꜱᴇ ᴄᴏɴᴠᴇʀᴛ ɪᴛ ᴛᴏ ᴀ ꜱᴜᴘᴇʀɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)

    replied = msg.reply_to_message
    if not replied or getattr(replied, "forum_topic_created", None):
        return await msg.reply("<b>ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ꜱᴛᴀʀᴛ ᴘᴜʀɢᴇ!</b>", parse_mode=ParseMode.HTML)

    await _run_purge_range(app, msg, silent=True)


@app.on_message(filters.command("del") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
@bot_can_del
@admin_required("can_delete_messages")
async def del_msg(app: Client, msg: Message):
    if msg.chat.type not in _ALLOWED_PURGE_CHATS:
        return await msg.reply("<b>ɪ ᴄᴀɴ'ᴛ ᴘᴜʀɢᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ɪɴ ᴀ ʙᴀꜱɪᴄ ɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)

    replied = msg.reply_to_message
    if not replied or getattr(replied, "forum_topic_created", None):
        return await msg.reply("<b>ᴡʜᴀᴛ ᴅᴏ ʏᴏᴜ ᴡᴀɴᴛ ᴛᴏ ᴅᴇʟᴇᴛᴇ?</b>", parse_mode=ParseMode.HTML)

    target_id = replied.id
    try:
        try:
            await app.delete_messages(chat_id=msg.chat.id, message_ids=[target_id, msg.id])
        except FloodWait as e:
            await asyncio.sleep(min(int(e.value), 60))
            await app.delete_messages(chat_id=msg.chat.id, message_ids=[target_id, msg.id])
    except MessageDeleteForbidden:
        await msg.reply("<b>ɪ ᴄᴀɴ'ᴛ ᴅᴇʟᴇᴛᴇ ᴛʜᴀᴛ ᴍᴇꜱꜱᴀɢᴇ (ᴛᴏᴏ ᴏʟᴅ ᴏʀ ʟᴀᴄᴋ ʀɪɢʜᴛꜱ).</b>", parse_mode=ParseMode.HTML)
    except Exception as e:
        await msg.reply(
            f"<b>ғᴀɪʟᴇᴅ ᴛᴏ ᴅᴇʟᴇᴛᴇ ᴍᴇssᴀɢᴇ:</b>\n<code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )
