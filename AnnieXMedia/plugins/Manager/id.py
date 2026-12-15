# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import LinkPreviewOptions, Message

from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


@app.on_message(filters.command("id") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def get_id(client, message: Message):
    chat, user, reply = message.chat, message.from_user, message.reply_to_message
    out = []

    if message.link:
        out.append(f'<b><a href="{html.escape(message.link)}">ᴍᴇssᴀɢᴇ ɪᴅ:</a></b> <code>{message.id}</code>')
    else:
        out.append(f"<b>ᴍᴇssᴀɢᴇ ɪᴅ:</b> <code>{message.id}</code>")

    if getattr(message, "message_thread_id", None):
        out.append(f"<b>ᴛᴏᴘɪᴄ ɪᴅ:</b> <code>{message.message_thread_id}</code>")

    if user:
        out.append(f'<b><a href="tg://user?id={user.id}">ʏᴏᴜʀ ɪᴅ:</a></b> <code>{user.id}</code>')
    elif message.sender_chat:
        out.append(f"<b>sᴇɴᴅᴇʀ ᴄʜᴀᴛ ɪᴅ:</b> <code>{message.sender_chat.id}</code>")

    if len(message.command) == 2:
        try:
            target = message.command[1]
            tgt_user = await client.get_users(target)
            if isinstance(tgt_user, list):
                tgt_user = tgt_user[0] if tgt_user else None
            if not tgt_user:
                return await message.reply_text(
                    "<b>ᴛʜɪs ᴜsᴇʀ ᴅᴏᴇsɴ'ᴛ ᴇxɪsᴛ.</b>",
                    parse_mode=ParseMode.HTML,
                )
            out.append(f'<b><a href="tg://user?id={tgt_user.id}">ᴜsᴇʀ ɪᴅ:</a></b> <code>{tgt_user.id}</code>')
        except Exception:
            return await message.reply_text(
                "<b>ᴛʜɪs ᴜsᴇʀ ᴅᴏᴇsɴ'ᴛ ᴇxɪsᴛ.</b>",
                parse_mode=ParseMode.HTML,
            )

    if chat.username and chat.type != ChatType.PRIVATE:
        out.append(f'<b><a href="https://t.me/{html.escape(chat.username)}">ᴄʜᴀᴛ ɪᴅ:</a></b> <code>{chat.id}</code>')
    else:
        out.append(f"<b>ᴄʜᴀᴛ ɪᴅ:</b> <code>{chat.id}</code>")

    if reply and not getattr(reply, "forum_topic_created", None):
        if reply.link:
            out.append(f'<b><a href="{html.escape(reply.link)}">ʀᴇᴘʟɪᴇᴅ ᴍᴇssᴀɢᴇ ɪᴅ:</a></b> <code>{reply.id}</code>')
        else:
            out.append(f"<b>ʀᴇᴘʟɪᴇᴅ ᴍᴇssᴀɢᴇ ɪᴅ:</b> <code>{reply.id}</code>")

        if reply.from_user:
            out.append(
                f'<b><a href="tg://user?id={reply.from_user.id}">ʀᴇᴘʟɪᴇᴅ ᴜsᴇʀ ɪᴅ:</a></b> '
                f"<code>{reply.from_user.id}</code>"
            )

        if reply.forward_from_chat:
            fwd_title = html.escape(reply.forward_from_chat.title or "Channel")
            out.append(
                f"ᴛʜᴇ ғᴏʀᴡᴀʀᴅᴇᴅ ᴄʜᴀɴɴᴇʟ <b>{fwd_title}</b> "
                f"ʜᴀs ɪᴅ <code>{reply.forward_from_chat.id}</code>"
            )
        elif getattr(reply, "forward_from", None):
            out.append(
                f"ғᴏʀᴡᴀʀᴅᴇᴅ ᴜsᴇʀ ɪᴅ: <code>{reply.forward_from.id}</code>"
            )

        if reply.sender_chat:
            out.append(f"ɪᴅ ᴏғ ᴛʜᴇ ʀᴇᴘʟɪᴇᴅ ᴄʜᴀᴛ/ᴄʜᴀɴɴᴇʟ: <code>{reply.sender_chat.id}</code>")

    await message.reply_text(
        "\n".join(out)[:4096],
        link_preview_options=LinkPreviewOptions(is_disabled=True),
        parse_mode=ParseMode.HTML,
    )
