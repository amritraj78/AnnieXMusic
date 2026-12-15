# Authored By Certified Coders © 2025
from datetime import datetime, timezone
import html
from pyrogram import filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS, OWNER_ID, LOGGER_ID
from AnnieXMedia import app


def extract_bug_content(msg: Message) -> str | None:
    raw = (msg.text or msg.caption or "").strip()
    return raw.split(None, 1)[1].strip() if " " in raw else None


@app.on_message(filters.command("bug") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def report_bug(_, msg: Message):
    if msg.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP, ChatType.FORUM):
        return await msg.reply_text("<b>ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ɪs ᴏɴʟʏ ғᴏʀ ɢʀᴏᴜᴘs.</b>", parse_mode=ParseMode.HTML)

    if not msg.from_user:
        return await msg.reply_text("<b>ᴄᴀɴɴᴏᴛ ʀᴇᴘᴏʀᴛ ʙᴜɢ ᴀs ᴀɴᴏɴʏᴍᴏᴜs ᴜsᴇʀ/ᴄʜᴀɴɴᴇʟ.</b>", parse_mode=ParseMode.HTML)

    bug_description = extract_bug_content(msg)
    if not bug_description:
        return await msg.reply_text("<b>ɴᴏ ʙᴜɢ ᴅᴇsᴄʀɪᴘᴛɪᴏɴ ᴘʀᴏᴠɪᴅᴇᴅ. ᴘʟᴇᴀsᴇ sᴘᴇᴄɪғʏ ᴛʜᴇ ʙᴜɢ.</b>", parse_mode=ParseMode.HTML)

    user_id = msg.from_user.id
    user_name = html.escape(msg.from_user.first_name or "User")
    mention = f"<a href='tg://user?id={user_id}'>{user_name}</a>"

    chat_reference = (
        f"@{html.escape(msg.chat.username)} / <code>{msg.chat.id}</code>"
        if msg.chat.username
        else f"ᴘʀɪᴠᴀᴛᴇ ɢʀᴏᴜᴘ / <code>{msg.chat.id}</code>"
    )

    current_date = datetime.now(timezone.utc).strftime("%d-%m-%Y")
    safe_desc = html.escape(bug_description[:1500])

    bug_report = (
        f"<b>#ʙᴜɢ ʀᴇᴘᴏʀᴛ</b>\n"
        f"<b>ʀᴇᴘᴏʀᴛᴇᴅ ʙʏ:</b> {mention}\n"
        f"<b>ᴜsᴇʀ ɪᴅ:</b> <code>{user_id}</code>\n"
        f"<b>ᴄʜᴀᴛ:</b> {chat_reference}\n"
        f"<b>ʙᴜɢ ᴅᴇsᴄʀɪᴘᴛɪᴏɴ:</b> <code>{safe_desc}</code>\n"
        f"<b>ᴅᴀᴛᴇ:</b> <code>{current_date}</code>"
    )

    if user_id == OWNER_ID:
        return await msg.reply_text(
            "<b>ʏᴏᴜ ᴀʀᴇ ᴛʜᴇ ᴏᴡɴᴇʀ ᴏғ ᴛʜᴇ ʙᴏᴛ. ᴘʟᴇᴀsᴇ ᴀᴅᴅʀᴇss ᴛʜᴇ ʙᴜɢ ᴅɪʀᴇᴄᴛʟʏ.</b>",
            parse_mode=ParseMode.HTML,
        )

    await msg.reply_text(
        "<b>ʙᴜɢ ʀᴇᴘᴏʀᴛᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ!</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close_data")]]
        ),
    )

    # Send report to log group
    buttons = [[InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close_send_photo")]]
    if msg.chat.username:
        link = f"https://t.me/{msg.chat.username}/{msg.id}"
        buttons.insert(0, [InlineKeyboardButton("ᴠɪᴇᴡ ʙᴜɢ", url=link)])
    elif str(msg.chat.id).startswith("-100"):
        internal_id = str(msg.chat.id)[4:]
        buttons.insert(0, [InlineKeyboardButton("ᴠɪᴇᴡ ʙᴜɢ", url=f"https://t.me/c/{internal_id}/{msg.id}")])

    try:
        await app.send_message(
            LOGGER_ID,
            bug_report,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(buttons),
            disable_web_page_preview=True,
        )
    except Exception:
        pass


@app.on_callback_query(filters.regex(r"^close_send_photo$") & ~BANNED_USERS)
@capture_callback_err
async def close_bug_report(_, query: CallbackQuery):
    if not query.message or not query.from_user:
        return await query.answer()
    if query.from_user.id not in SUDOERS:
        try:
            member = await app.get_chat_member(query.message.chat.id, query.from_user.id)
            is_owner = member.status == ChatMemberStatus.OWNER
            can_del = bool(member.privileges and member.privileges.can_delete_messages)
            if not (is_owner or can_del):
                return await query.answer("ʏᴏᴜ ᴅᴏɴ'ᴛ ʜᴀᴠᴇ ᴘᴇʀᴍɪssɪᴏɴ ᴛᴏ ᴅᴇʟᴇᴛᴇ ᴛʜɪs.", show_alert=True)
        except Exception:
            return await query.answer("ᴄᴏᴜʟᴅ ɴᴏᴛ ᴠᴇʀɪғʏ ᴀᴄᴄᴇss.", show_alert=True)

    await query.answer()
    try:
        await query.message.delete()
    except Exception:
        pass
