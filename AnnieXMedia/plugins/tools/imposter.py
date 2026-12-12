# Authored By Certified Coders © 2025
import html
from pyrogram import enums, filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.mongo.pretenderdb import (
    impo_off, impo_on, check_pretender,
    add_userdata, get_userdata,
)
from AnnieXMedia.utils.admin_filters import admin_filter
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS

_pretender_cache: dict[int, bool] = {}


def _clean_field(val: str | None, fallback: str = "") -> str:
    if not val:
        return html.escape(fallback)
    return html.escape(val.strip()[:64])


async def _is_pretender_enabled(chat_id: int) -> bool:
    try:
        return await check_pretender(chat_id)
    except Exception:
        return False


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


def _imposter_markup(cid: int, cur: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⚡ ᴇɴᴀʙʟᴇ", callback_data=f"imptog|{cid}|1"),
                InlineKeyboardButton("⛔ ᴅɪꜱᴀʙʟᴇᴅ" if not cur else "⏸ ᴅɪꜱᴀʙʟᴇ", callback_data=f"imptog|{cid}|0"),
            ],
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close"),
            ],
        ]
    )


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
    is_enabled = await check_pretender(message.chat.id)
    if len(message.command) == 1:
        lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if is_enabled else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
        return await message.reply(
            f"🕵️ <b>ᴘʀᴇᴛᴇɴᴅᴇʀ / ɪᴍᴘᴏꜱᴛᴇʀ ᴡᴀᴛᴄʜᴇʀ :</b> <code>{lbl}</code>\n"
            "• <b>ᴜꜱᴀɢᴇ :</b> <code>/imposter on</code> | <code>/imposter off</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_imposter_markup(message.chat.id, is_enabled),
        )
    action = message.command[1].lower()
    chat_title = _clean_field(message.chat.title, "this chat")
    if action in ("enable", "on", "1", "yes"):
        await impo_on(message.chat.id)
        _pretender_cache[message.chat.id] = True
        await message.reply(
            f"✅ <b>ᴇɴᴀʙʟᴇᴅ ᴘʀᴇᴛᴇɴᴅᴇʀ ᴡᴀᴛᴄʜᴇʀ ꜰᴏʀ</b> {chat_title}",
            parse_mode=ParseMode.HTML,
            reply_markup=_imposter_markup(message.chat.id, True),
        )
    elif action in ("disable", "off", "0", "no"):
        await impo_off(message.chat.id)
        _pretender_cache[message.chat.id] = False
        await message.reply(
            f"⛔ <b>ᴅɪꜱᴀʙʟᴇᴅ ᴘʀᴇᴛᴇɴᴅᴇʀ ᴡᴀᴛᴄʜᴇʀ ꜰᴏʀ</b> {chat_title}",
            parse_mode=ParseMode.HTML,
            reply_markup=_imposter_markup(message.chat.id, False),
        )
    else:
        await message.reply(
            "• <b>ᴜꜱᴀɢᴇ :</b> <code>/imposter on</code> | <code>/imposter off</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_imposter_markup(message.chat.id, is_enabled),
        )


@app.on_callback_query(filters.regex(r"^imptog\|(-?\d+)\|(0|1)$") & ~BANNED_USERS)
@capture_callback_err
async def cb_imposter_toggle(client, cb: CallbackQuery):
    parts = cb.data.split("|")
    cid, target = int(parts[1]), parts[2] == "1"
    uid = cb.from_user.id if cb.from_user else 0
    is_anon = bool(cb.message and cb.message.sender_chat and cb.message.chat and cb.message.sender_chat.id == cb.message.chat.id)
    if not is_anon and uid not in SUDOERS:
        try:
            u = await client.get_chat_member(cid, uid)
            if u.status not in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER):
                return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
        except Exception:
            return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
    await (impo_on(cid) if target else impo_off(cid))
    _pretender_cache[cid] = target
    await cb.answer(f"ɪᴍᴘᴏꜱᴛᴇʀ: {'ᴏɴ' if target else 'ᴏꜰꜰ'}")
    try:
        lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if target else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
        await cb.edit_message_text(
            f"🕵️ <b>ᴘʀᴇᴛᴇɴᴅᴇʀ / ɪᴍᴘᴏꜱᴛᴇʀ ᴡᴀᴛᴄʜᴇʀ :</b> <code>{lbl}</code>\n"
            "• <b>ᴜꜱᴀɢᴇ :</b> <code>/imposter on</code> | <code>/imposter off</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_imposter_markup(cid, target),
        )
    except Exception:
        pass
