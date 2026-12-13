# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
import tempfile
from pyrogram import filters
from pyrogram.enums import ChatType, ChatMemberStatus, ParseMode
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from AnnieXMedia import app
from AnnieXMedia.utils.admin_filters import admin_filter
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

# ------------------- Utility Functions ------------------- #

def is_group(message: Message) -> bool:
    return bool(
        message.chat
        and message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP, ChatType.FORUM)
    )


def _safe_err(err: Exception) -> str:
    return html.escape(str(err).replace("`", "'"))

async def has_permission(message: Message, permission: str) -> bool:
    if message.sender_chat and message.sender_chat.id == message.chat.id:
        return True
    if not message.from_user:
        return False
    try:
        member = await app.get_chat_member(message.chat.id, message.from_user.id)
        return bool(
            getattr(getattr(member, "privileges", None), permission, False)
            or member.status in (ChatMemberStatus.OWNER, "creator")
        )
    except Exception:
        return False

def admin_mention(message: Message) -> str:
    if message.from_user:
        return message.from_user.mention
    if message.sender_chat:
        return html.escape(message.sender_chat.title or "Admin")
    return "Admin"

def _replied_msg(message: Message):
    rep = getattr(message, "reply_to_message", None)
    if rep and not getattr(rep, "forum_topic_created", None):
        return rep
    return None

def _view_btn(msg: Message):
    try:
        link = getattr(msg, "link", None) or ""
        if isinstance(link, str) and link.startswith("https://"):
            return InlineKeyboardMarkup([[InlineKeyboardButton("📝 ᴠɪᴇᴡ ᴍᴇssᴀɢᴇ", url=link)]])
        return None
    except Exception:
        return None

# ------------------- Pin Message ------------------- #

@app.on_message(filters.command("pin") & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def pin(_, message: Message):
    if not is_group(message):
        return await message.reply_text("<b>ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴡᴏʀᴋs ᴏɴʟʏ ɪɴ ɢʀᴏᴜᴘs!</b>", parse_mode=ParseMode.HTML)

    replied = _replied_msg(message)
    if not replied:
        return await message.reply_text("<b>ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ ᴛᴏ ᴘɪɴ ɪᴛ!</b>", parse_mode=ParseMode.HTML)

    if not await has_permission(message, "can_pin_messages"):
        return await message.reply_text("<b>ʏᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ ᴘɪɴ ᴍᴇssᴀɢᴇs.</b>", parse_mode=ParseMode.HTML)

    try:
        await replied.pin()
        chat_title = html.escape(message.chat.title or "Group")
        await message.reply_text(
            f"<b>sᴜᴄᴄᴇssғᴜʟʟʏ ᴘɪɴɴᴇᴅ ᴍᴇssᴀɢᴇ!</b>\n\n<b>ᴄʜᴀᴛ:</b> {chat_title}\n<b>ᴀᴅᴍɪɴ:</b> {admin_mention(message)}",
            parse_mode=ParseMode.HTML,
            reply_markup=_view_btn(replied),
        )
    except Exception as e:
        await message.reply_text(
            f"<b>ғᴀɪʟᴇᴅ ᴛᴏ ᴘɪɴ ᴍᴇssᴀɢᴇ:</b>\n<code>{_safe_err(e)}</code>",
            parse_mode=ParseMode.HTML,
        )

# ------------------- Unpin Message ------------------- #

@app.on_message(filters.command("unpin") & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def unpin(_, message: Message):
    if not is_group(message):
        return await message.reply_text("<b>ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴡᴏʀᴋs ᴏɴʟʏ ɪɴ ɢʀᴏᴜᴘs!</b>", parse_mode=ParseMode.HTML)

    replied = _replied_msg(message)
    if not replied:
        return await message.reply_text("<b>ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ ᴛᴏ ᴜɴᴘɪɴ ɪᴛ!</b>", parse_mode=ParseMode.HTML)

    if not await has_permission(message, "can_pin_messages"):
        return await message.reply_text("<b>ʏᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ ᴜɴᴘɪɴ ᴍᴇssᴀɢᴇs.</b>", parse_mode=ParseMode.HTML)

    try:
        await replied.unpin()
        chat_title = html.escape(message.chat.title or "Group")
        await message.reply_text(
            f"<b>sᴜᴄᴄᴇssғᴜʟʟʏ ᴜɴᴘɪɴɴᴇᴅ ᴍᴇssᴀɢᴇ!</b>\n\n<b>ᴄʜᴀᴛ:</b> {chat_title}\n<b>ᴀᴅᴍɪɴ:</b> {admin_mention(message)}",
            parse_mode=ParseMode.HTML,
            reply_markup=_view_btn(replied),
        )
    except Exception as e:
        await message.reply_text(
            f"<b>ғᴀɪʟᴇᴅ ᴛᴏ ᴜɴᴘɪɴ ᴍᴇssᴀɢᴇ:</b>\n<code>{_safe_err(e)}</code>",
            parse_mode=ParseMode.HTML,
        )

# ------------------- Set / Remove Photo, Title, Description ------------------- #

@app.on_message(filters.command("setphoto") & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def set_photo(_, message: Message):
    if not is_group(message):
        return await message.reply_text("<b>ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴡᴏʀᴋs ᴏɴʟʏ ɪɴ ɢʀᴏᴜᴘs!</b>", parse_mode=ParseMode.HTML)
    target = _replied_msg(message)
    if not target:
        return await message.reply_text("<b>ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴘʜᴏᴛᴏ ᴏʀ ᴅᴏᴄᴜᴍᴇɴᴛ.</b>", parse_mode=ParseMode.HTML)
    if not await has_permission(message, "can_change_info"):
        return await message.reply_text("<b>ʏᴏᴜ ʟᴀᴄᴋ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ ᴄʜᴀɴɢᴇ ɢʀᴏᴜᴘ ɪɴғᴏ.</b>", parse_mode=ParseMode.HTML)

    file_id = None
    is_doc_img = False

    if getattr(target, "photo", None):
        file_id = target.photo.file_id
    elif getattr(target, "document", None) and getattr(target.document, "mime_type", ""):
        if target.document.mime_type.startswith("image/"):
            if (getattr(target.document, "file_size", 0) or 0) > 10 * 1024 * 1024:
                return await message.reply_text("<b>ɪᴍᴀɢᴇ ᴅᴏᴄᴜᴍᴇɴᴛ ᴍᴜsᴛ ʙᴇ ᴜɴᴅᴇʀ 10 ᴍʙ.</b>", parse_mode=ParseMode.HTML)
            file_id = target.document.file_id
            is_doc_img = True

    if not file_id:
        return await message.reply_text("<b>ᴘʟᴇᴀsᴇ ʀᴇᴘʟʏ ᴡɪᴛʜ ᴀɴ ɪᴍᴀɢᴇ (ᴘʜᴏᴛᴏ ᴏʀ ɪᴍᴀɢᴇ ᴅᴏᴄᴜᴍᴇɴᴛ).</b>", parse_mode=ParseMode.HTML)

    tmp_path = None
    try:
        if is_doc_img:
            fd, tmp_path = tempfile.mkstemp(prefix="gphoto_", suffix=".jpg")
            os.close(fd)
            downloaded = await app.download_media(target, file_name=tmp_path)
            if not downloaded:
                raise ValueError("Failed to download image document")
            await app.set_chat_photo(chat_id=message.chat.id, photo=downloaded)
        else:
            await app.set_chat_photo(chat_id=message.chat.id, photo=file_id)
        await message.reply_text(
            f"<b>ɢʀᴏᴜᴘ ᴘʜᴏᴛᴏ ᴜᴘᴅᴀᴛᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ!</b>\nʙʏ {admin_mention(message)}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(
            f"<b>ғᴀɪʟᴇᴅ ᴛᴏ sᴇᴛ ᴘʜᴏᴛᴏ:</b>\n<code>{_safe_err(e)}</code>",
            parse_mode=ParseMode.HTML,
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                await asyncio.to_thread(os.remove, tmp_path)

@app.on_message(filters.command("removephoto") & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def remove_photo(_, message: Message):
    if not is_group(message):
        return await message.reply_text("<b>ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴡᴏʀᴋs ᴏɴʟʏ ɪɴ ɢʀᴏᴜᴘs!</b>", parse_mode=ParseMode.HTML)
    if not await has_permission(message, "can_change_info"):
        return await message.reply_text("<b>ʏᴏᴜ ʟᴀᴄᴋ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ ᴄʜᴀɴɢᴇ ɢʀᴏᴜᴘ ɪɴғᴏ.</b>", parse_mode=ParseMode.HTML)
    try:
        await app.delete_chat_photo(message.chat.id)
        await message.reply_text(
            f"<b>ɢʀᴏᴜᴘ ᴘʜᴏᴛᴏ ʀᴇᴍᴏᴠᴇᴅ!</b>\nʙʏ {admin_mention(message)}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(
            f"<b>ғᴀɪʟᴇᴅ ᴛᴏ ʀᴇᴍᴏᴠᴇ ᴘʜᴏᴛᴏ:</b>\n<code>{_safe_err(e)}</code>",
            parse_mode=ParseMode.HTML,
        )

@app.on_message(filters.command("settitle") & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def set_title(_, message: Message):
    if not is_group(message):
        return await message.reply_text("<b>ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴡᴏʀᴋs ᴏɴʟʏ ɪɴ ɢʀᴏᴜᴘs!</b>", parse_mode=ParseMode.HTML)
    if not await has_permission(message, "can_change_info"):
        return await message.reply_text("<b>ʏᴏᴜ ʟᴀᴄᴋ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ ᴄʜᴀɴɢᴇ ɢʀᴏᴜᴘ ɪɴғᴏ.</b>", parse_mode=ParseMode.HTML)

    title = None
    replied = _replied_msg(message)
    if len(message.command) > 1:
        parts = (message.text or message.caption or "").split(None, 1)
        title = parts[1].strip() if len(parts) > 1 else None
    elif replied and getattr(replied, "text", None):
        title = replied.text.strip()

    if not title:
        return await message.reply_text("<b>ᴘʟᴇᴀsᴇ ᴘʀᴏᴠɪᴅᴇ ᴀ ɴᴇᴡ ᴛɪᴛʟᴇ.</b>", parse_mode=ParseMode.HTML)

    try:
        await message.chat.set_title(title)
        await message.reply_text(
            f"<b>ɢʀᴏᴜᴘ ɴᴀᴍᴇ ᴄʜᴀɴɢᴇᴅ ᴛᴏ:</b> {html.escape(title)}\nʙʏ {admin_mention(message)}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(
            f"<b>ғᴀɪʟᴇᴅ ᴛᴏ sᴇᴛ ᴛɪᴛʟᴇ:</b>\n<code>{_safe_err(e)}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(filters.command(["setdescription", "setdiscription"]) & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def set_description(_, message: Message):
    if not is_group(message):
        return await message.reply_text("<b>ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴡᴏʀᴋs ᴏɴʟʏ ɪɴ ɢʀᴏᴜᴘs!</b>", parse_mode=ParseMode.HTML)
    if not await has_permission(message, "can_change_info"):
        return await message.reply_text("<b>ʏᴏᴜ ʟᴀᴄᴋ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ ᴄʜᴀɴɢᴇ ɢʀᴏᴜᴘ ɪɴғᴏ.</b>", parse_mode=ParseMode.HTML)

    desc = None
    replied = _replied_msg(message)
    if len(message.command) > 1:
        parts = (message.text or message.caption or "").split(None, 1)
        desc = parts[1].strip() if len(parts) > 1 else None
    elif replied and getattr(replied, "text", None):
        desc = replied.text.strip()

    if not desc:
        return await message.reply_text("<b>ᴘʟᴇᴀsᴇ ᴘʀᴏᴠɪᴅᴇ ᴀ ɴᴇᴡ ᴅᴇsᴄʀɪᴘᴛɪᴏɴ.</b>", parse_mode=ParseMode.HTML)

    try:
        await message.chat.set_description(desc)
        await message.reply_text(
            f"<b>ɢʀᴏᴜᴘ ᴅᴇsᴄʀɪᴘᴛɪᴏɴ ᴜᴘᴅᴀᴛᴇᴅ!</b>\nʙʏ {admin_mention(message)}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(
            f"<b>ғᴀɪʟᴇᴅ ᴛᴏ sᴇᴛ ᴅᴇsᴄʀɪᴘᴛɪᴏɴ:</b>\n<code>{_safe_err(e)}</code>",
            parse_mode=ParseMode.HTML,
        )
