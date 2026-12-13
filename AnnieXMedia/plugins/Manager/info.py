# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram import filters, enums
from pyrogram.errors import PeerIdInvalid, RPCError, FloodWait
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton

from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


def get_full_name(user):
    first = user.first_name or "Deleted"
    return f"{first} {user.last_name}" if user.last_name else first


def get_last_seen(status):
    if isinstance(status, str):
        status = status.replace("UserStatus.", "").lower()
    elif isinstance(status, enums.UserStatus):
        status = status.name.lower()

    return {
        "online": "☑️ ᴏɴʟɪɴᴇ",
        "offline": "❄️ ᴏғғʟɪɴᴇ",
        "recently": "⏱ ʀᴇᴄᴇɴᴛʟʏ",
        "last_week": "🗓 ʟᴀsᴛ ᴡᴇᴇᴋ",
        "last_month": "📆 ʟᴀsᴛ ᴍᴏɴᴛʜ",
        "long_ago": "😴 ʟᴏɴɢ ᴛɪᴍᴇ ᴀɢᴏ"
    }.get(status, "❓ ᴜɴᴋɴᴏᴡɴ")


async def _send_whois(message: Message, _retried: bool = False):
    loading = None

    async def _send_or_edit(txt: str):
        if loading is not None:
            try:
                await app.edit_message_text(
                    chat_id=message.chat.id,
                    message_id=loading.id,
                    text=txt,
                    parse_mode=enums.ParseMode.HTML,
                )
                return
            except Exception:
                pass
        await message.reply(txt, parse_mode=enums.ParseMode.HTML)

    try:
        if len(message.command) > 1:
            user = await app.get_users(message.command[1])
            if isinstance(user, list):
                user = user[0] if user else None
        elif message.reply_to_message and not getattr(
            message.reply_to_message, "forum_topic_created", None
        ):
            user = message.reply_to_message.from_user
        else:
            user = message.from_user

        if not user:
            return await message.reply(
                "❌ <b>ᴜɴᴀʙʟᴇ ᴛᴏ ғɪɴᴅ ᴜsᴇʀ ɪɴғᴏ.</b>",
                parse_mode=enums.ParseMode.HTML,
            )

        loading = await message.reply(
            "🔍 <b>ɢᴀᴛʜᴇʀɪɴɢ ᴜsᴇʀ ɪɴғᴏ...</b>",
            parse_mode=enums.ParseMode.HTML,
        )

        try:
            chat_user = await app.get_chat(user.id)
        except Exception:
            chat_user = None

        name = html.escape(get_full_name(user))
        username = f"@{html.escape(user.username)}" if user.username else "ɴ/ᴀ"
        bio = html.escape(chat_user.bio) if getattr(chat_user, "bio", None) else "ɴᴏ ʙɪᴏ"
        dc_id = html.escape(str(getattr(user, "dc_id", None) or "ɴ/ᴀ"))
        last_seen = html.escape(get_last_seen(user.status))
        lang = html.escape(str(getattr(user, "language_code", None) or "ɴ/ᴀ"))

        text = (
            f"👤 <b>ᴜsᴇʀ ɪɴғᴏ</b>\n"
            f"━━━━━━━━━━━━━━━\n"
            f"➣ <b>ᴜsᴇʀ ɪᴅ:</b> <code>{user.id}</code>\n"
            f"➣ <b>ɴᴀᴍᴇ:</b> {name}\n"
            f"➣ <b>ᴜsᴇʀɴᴀᴍᴇ:</b> {username}\n"
            f"➣ <b>ʟᴀsᴛ sᴇᴇɴ:</b> {last_seen}\n"
            f"➣ <b>ᴅᴀᴛᴀᴄᴇɴᴛᴇʀ ɪᴅ:</b> {dc_id}\n"
            f"➣ <b>ʟᴀɴɢᴜᴀɢᴇ:</b> {lang}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"➣ <b>ᴠᴇʀɪғɪᴇᴅ:</b> {'ʏᴇs ✅' if user.is_verified else 'ɴᴏ 🥀'}\n"
            f"➣ <b>ᴘʀᴇᴍɪᴜᴍ:</b> {'ʏᴇs ☑️' if user.is_premium else 'ɴᴏ 🥀'}\n"
            f"➣ <b>ʙᴏᴛ:</b> {'ʏᴇs 🤖' if user.is_bot else 'ɴᴏ 👤'}\n"
            f"➣ <b>sᴄᴀᴍ ᴀᴄᴄᴏᴜɴᴛ:</b> {'ʏᴇs ⚠️' if getattr(user, 'is_scam', False) else 'ɴᴏ ☑️'}\n"
            f"➣ <b>ғᴀᴋᴇ ᴀᴄᴄᴏᴜɴᴛ:</b> {'ʏᴇs 🎭' if getattr(user, 'is_fake', False) else 'ɴᴏ ☑️'}\n"
            f"➣ <b>ᴘʀᴏғɪʟᴇ ᴘɪᴄᴛᴜʀᴇ:</b> {'ʏᴇs 🌠' if user.photo else 'ɴᴏ 🥀'}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"➣ <b>ʙɪᴏ:</b> <code>{bio}</code>"
        )

        if user.username:
            buttons = InlineKeyboardMarkup([[
                InlineKeyboardButton("👤 ᴠɪᴇᴡ ᴘʀᴏғɪʟᴇ", url=f"https://t.me/{user.username}"),
            ]])
        else:
            buttons = InlineKeyboardMarkup([[
                InlineKeyboardButton("👤 ᴠɪᴇᴡ ᴘʀᴏғɪʟᴇ", url=f"tg://openmessage?user_id={user.id}"),
            ]])

        try:
            await app.edit_message_text(
                chat_id=message.chat.id,
                message_id=loading.id,
                text=text,
                parse_mode=enums.ParseMode.HTML,
                reply_markup=buttons,
            )
        except RPCError as btn_err:
            if "BUTTON_" not in str(btn_err).upper():
                raise
            await app.edit_message_text(
                chat_id=message.chat.id,
                message_id=loading.id,
                text=text,
                parse_mode=enums.ParseMode.HTML,
            )

    except PeerIdInvalid:
        await _send_or_edit("🥀 ɪ ᴄᴏᴜʟᴅɴ'ᴛ ꜰɪɴᴅ ᴛʜᴀᴛ ᴜsᴇʀ.")
    except FloodWait as e:
        if _retried:
            return await _send_or_edit(f"⏳ Rate limit exceeded. Wait {int(e.value)}s.")
        if loading is not None:
            try:
                await loading.delete()
            except Exception:
                pass
        await asyncio.sleep(min(int(e.value), 60))
        return await _send_whois(message, _retried=True)
    except RPCError as e:
        await _send_or_edit(f"⚠️ ʀᴘᴄ ᴇʀʀᴏʀ:\n<code>{html.escape(str(e))}</code>")
    except Exception as e:
        await _send_or_edit(f"🥀 ᴇʀʀᴏʀ:\n<code>{html.escape(str(e))}</code>")


@app.on_message(filters.command(["info", "userinfo", "whois"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def whois_handler(_, message: Message):
    return await _send_whois(message, _retried=False)
