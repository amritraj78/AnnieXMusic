# Authored By Certified Coders © 2025
import asyncio
import html
import os
from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import Message
from pyrogram.errors import FloodWait, ChannelInvalid, ChannelPrivate
from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.admin_filters import admin_filter
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS, BOT_USERNAME


def _write_group_file(file_path: str, group_data: dict) -> None:
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as file:
        for key, value in group_data.items():
            file.write(f"{key}: {value}\n")


def _cleanup_file(file_path: str | None) -> None:
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except Exception:
            pass


@app.on_message(
    filters.command("givelink")
    & filters.group
    & admin_filter
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def give_link_command(client: Client, message: Message):
    if message.from_user and not (message.sender_chat and message.sender_chat.id == message.chat.id):
        try:
            mem = await client.get_chat_member(message.chat.id, message.from_user.id)
            if mem.status != ChatMemberStatus.OWNER and not (
                mem.privileges and mem.privileges.can_invite_users
            ):
                return await message.reply_text("❌ <b>ʏᴏᴜ ɴᴇᴇᴅ <code>can_invite_users</code> ᴘᴇʀᴍɪssɪᴏɴ.</b>", parse_mode=ParseMode.HTML)
        except Exception:
            return
    try:
        link = await app.export_chat_invite_link(message.chat.id)
        title = html.escape(message.chat.title or "this chat")
        await message.reply_text(
            f"🔗 <b>ɪɴᴠɪᴛᴇ ʟɪɴᴋ ғᴏʀ</b> <code>{title}</code>:\n{html.escape(link)}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(
            f"❌ ᴇʀʀᴏʀ ɢᴇɴᴇʀᴀᴛɪɴɢ ʟɪɴᴋ:\n<code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(
    filters.command(["link", "invitelink"], prefixes=["/", "!", ".", "#", "?"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def link_command_handler(client: Client, message: Message):
    if len(message.command) != 2:
        return await message.reply(
            "<b>ᴜsᴀɢᴇ:</b> <code>/link &lt;group_id&gt;</code>",
            parse_mode=ParseMode.HTML,
        )

    file_name = None

    try:
        cid = int(message.command[1])
        file_name = f"cache/group_info_{cid}_{message.id}.txt"
        chat = await client.get_chat(cid)
        if not chat:
            return await message.reply("⚠️ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғᴇᴛᴄʜ ɢʀᴏᴜᴘ ɪɴғᴏ.</b>", parse_mode=ParseMode.HTML)

        try:
            invite_link = await client.export_chat_invite_link(chat.id)
        except (ChannelInvalid, ChannelPrivate):
            return await message.reply("🚫 <b>ɪ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴀᴄᴄᴇss ᴛᴏ ᴛʜɪs ɢʀᴏᴜᴘ/ᴄʜᴀɴɴᴇʟ.</b>", parse_mode=ParseMode.HTML)
        except FloodWait as e:
            return await message.reply(f"⏳ ʀᴀᴛᴇ ʟɪᴍɪᴛ: ᴡᴀɪᴛ <code>{int(e.value)}</code> seconds.", parse_mode=ParseMode.HTML)

        group_data = {
            "id": chat.id,
            "type": str(chat.type),
            "title": chat.title,
            "members_count": chat.members_count,
            "description": chat.description,
            "invite_link": invite_link,
            "is_verified": chat.is_verified,
            "is_restricted": chat.is_restricted,
            "is_creator": chat.is_creator,
            "is_scam": chat.is_scam,
            "is_fake": chat.is_fake,
            "dc_id": chat.dc_id,
            "has_protected_content": chat.has_protected_content,
        }

        await asyncio.to_thread(_write_group_file, file_name, group_data)

        safe_title = html.escape((chat.title or "Unknown")[:180])
        bot_u = html.escape(getattr(app, "username", None) or BOT_USERNAME or "")
        caption = (
            f"📂 <b>ɢʀᴏᴜᴘ ɪɴғᴏ ꜰᴏʀ</b> <code>{safe_title}</code>\n"
            f"📌 <b>sᴄʀᴀᴘᴇᴅ ʙʏ:</b> @{bot_u}"
        )
        await client.send_document(
            chat_id=message.chat.id,
            document=file_name,
            caption=caption,
            parse_mode=ParseMode.HTML,
        )

    except ValueError:
        await message.reply("❌ <b>ɪɴᴠᴀʟɪᴅ ɢʀᴏᴜᴘ ɪᴅ. ᴘʟᴇᴀsᴇ ᴘʀᴏᴠɪᴅᴇ ᴀ ᴠᴀʟɪᴅ ɢʀᴏᴜᴘ ɪᴅ.</b>", parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(
            f"❌ ᴇʀʀᴏʀ:\n<code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )

    finally:
        await asyncio.to_thread(_cleanup_file, file_name)
