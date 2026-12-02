# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message
from AnnieXMedia import app
from AnnieXMedia.mongo.pretenderdb import (
    impo_off, impo_on, check_pretender,
    add_userdata, get_userdata,
)
from AnnieXMedia.utils.admin_filters import admin_filter
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

_pretender_cache: dict[int, bool] = {}


def _clean_field(val: str | None, fallback: str = "") -> str:
    if not val:
        return html.escape(fallback)
    return html.escape(val.strip()[:64])


async def _is_pretender_enabled(chat_id: int) -> bool:
    if chat_id in _pretender_cache:
        return _pretender_cache[chat_id]
    enabled = await check_pretender(chat_id)
    if len(_pretender_cache) > 2048:
        _pretender_cache.clear()
    _pretender_cache[chat_id] = enabled
    return enabled


@app.on_message(filters.group & ~filters.bot & ~filters.via_bot, group=69)
async def chk_usr(_, message: Message):
    if not message.from_user or message.sender_chat or not await _is_pretender_enabled(message.chat.id):
        return

    user = message.from_user
    usernamebefore, first_name, lastname_before = await get_userdata(user.id)
    if usernamebefore is None and first_name is None and lastname_before is None:
        return await add_userdata(user.id, user.username, user.first_name, user.last_name)

    changed = (
        usernamebefore != user.username
        or first_name != user.first_name
        or lastname_before != user.last_name
    )
    if not changed:
        return

    await add_userdata(user.id, user.username, user.first_name, user.last_name)

    msg = (
        "<b>🔓 ᴘʀᴇᴛᴇɴᴅᴇʀ ᴅᴇᴛᴇᴄᴛᴇᴅ 🔓</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"<b>🍊 ɴᴀᴍᴇ</b> : {user.mention}\n"
        f"<b>🍅 ᴜsᴇʀ ɪᴅ</b> : <code>{user.id}</code>\n"
        "━━━━━━━━━━━━━━━\n\n"
    )
    if usernamebefore != user.username:
        ub = _clean_field(f"@{usernamebefore}" if usernamebefore else None, "NO USERNAME")
        ua = _clean_field(f"@{user.username}" if user.username else None, "NO USERNAME")
        msg += (
            "<b>🐻‍❄️ ᴄʜᴀɴɢᴇᴅ ᴜsᴇʀɴᴀᴍᴇ 🐻‍❄️</b>\n"
            "━━━━━━━━━━━━━━━\n"
            f"<b>🎭 ғʀᴏᴍ</b> : {ub}\n"
            f"<b>🍜 ᴛᴏ</b> : {ua}\n"
            "━━━━━━━━━━━━━━━\n\n"
        )
    if first_name != user.first_name:
        msg += (
            "<b>🪧 ᴄʜᴀɴɢᴇs ғɪʀsᴛ ɴᴀᴍᴇ 🪧</b>\n"
            "━━━━━━━━━━━━━━━\n"
            f"<b>🔐 ғʀᴏᴍ</b> : {_clean_field(first_name, 'NONE')}\n"
            f"<b>🍓 ᴛᴏ</b> : {_clean_field(user.first_name, 'NONE')}\n"
            "━━━━━━━━━━━━━━━\n\n"
        )
    if lastname_before != user.last_name:
        lb = _clean_field(lastname_before, "NO LAST NAME")
        la = _clean_field(user.last_name, "NO LAST NAME")
        msg += (
            "<b>🪧 ᴄʜᴀɴɢᴇs ʟᴀsᴛ ɴᴀᴍᴇ 🪧</b>\n"
            "━━━━━━━━━━━━━━━\n"
            f"<b>🚏ғʀᴏᴍ</b> : {lb}\n"
            f"<b>🍕 ᴛᴏ</b> : {la}\n"
            "━━━━━━━━━━━━━━━\n\n"
        )
    try:
        await message.reply_photo(
            "https://telegra.ph/file/58afe55fee5ae99d6901b.jpg",
            caption=msg,
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        try:
            await message.reply_text(msg, parse_mode=ParseMode.HTML)
        except Exception:
            pass


@app.on_message(
    filters.group
    & filters.command("imposter")
    & ~filters.bot
    & ~filters.via_bot
    & ~BANNED_USERS
    & admin_filter
)
@capture_err
async def set_mataa(_, message: Message):
    if len(message.command) == 1:
        return await message.reply(
            "ᴅᴇᴛᴇᴄᴛ ᴘʀᴇᴛᴇɴᴅᴇʀ ᴜsᴇʀs <b>ᴜsᴀɢᴇ:</b> <code>/imposter enable|disable</code>",
            parse_mode=ParseMode.HTML,
        )
    action = message.command[1].lower()
    is_enabled = await check_pretender(message.chat.id)
    chat_title = _clean_field(message.chat.title, "this chat")
    if action in ("enable", "on"):
        if is_enabled:
            await message.reply("<b>ᴘʀᴇᴛᴇɴᴅᴇʀ ᴍᴏᴅᴇ ɪs ᴀʟʀᴇᴀᴅʏ ᴇɴᴀʙʟᴇᴅ.</b>", parse_mode=ParseMode.HTML)
        else:
            await impo_on(message.chat.id)
            _pretender_cache[message.chat.id] = True
            await message.reply(f"<b>sᴜᴄᴄᴇssғᴜʟʟʏ ᴇɴᴀʙʟᴇᴅ ᴘʀᴇᴛᴇɴᴅᴇʀ ᴍᴏᴅᴇ ғᴏʀ</b> {chat_title}", parse_mode=ParseMode.HTML)
    elif action in ("disable", "off"):
        if not is_enabled:
            await message.reply("<b>ᴘʀᴇᴛᴇɴᴅᴇʀ ᴍᴏᴅᴇ ɪs ᴀʟʀᴇᴀᴅʏ ᴅɪsᴀʙʟᴇᴅ.</b>", parse_mode=ParseMode.HTML)
        else:
            await impo_off(message.chat.id)
            _pretender_cache[message.chat.id] = False
            await message.reply(f"<b>sᴜᴄᴄᴇssғᴜʟʟʏ ᴅɪsᴀʙʟᴇᴅ ᴘʀᴇᴛᴇɴᴅᴇʀ ᴍᴏᴅᴇ ғᴏʀ</b> {chat_title}", parse_mode=ParseMode.HTML)
    else:
        await message.reply("<b>ᴅᴇᴛᴇᴄᴛ ᴘʀᴇᴛᴇɴᴅᴇʀ ᴜsᴇʀs ᴜsᴀɢᴇ : /imposter enable|disable</b>", parse_mode=ParseMode.HTML)
