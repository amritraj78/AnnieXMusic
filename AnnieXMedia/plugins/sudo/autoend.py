# Authored By Certified Coders © 2025
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import autoend_off, autoend_on, is_autoend
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS


def _autoend_markup(cur: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⚡ ᴇɴᴀʙʟᴇ",
                    callback_data="aend|1",
                ),
                InlineKeyboardButton(
                    "⛔ ᴅɪꜱᴀʙʟᴇᴅ" if not cur else "⏸ ᴅɪꜱᴀʙʟᴇ",
                    callback_data="aend|0",
                ),
            ],
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close"),
            ],
        ]
    )


def _autoend_text(cur: bool) -> str:
    lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
    desc = (
        "ᴀꜱꜱɪꜱᴛᴀɴᴛ ᴡɪʟʟ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ʟᴇᴀᴠᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛꜱ ᴡʜᴇɴ ɴᴏ ʟɪꜱᴛᴇɴᴇʀꜱ ʀᴇᴍᴀɪɴ."
        if cur
        else "ʙᴏᴛ ᴡɪʟʟ ꜱᴛᴀʏ ɪɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛꜱ ᴇᴠᴇɴ ᴡʜᴇɴ ᴇᴍᴘᴛʏ."
    )
    return (
        f"⏱️ <b>ᴀᴜᴛᴏ ᴇɴᴅ ꜱᴛʀᴇᴀᴍ :</b> <code>{lbl}</code>\n"
        f"<i>{desc}</i>\n\n"
        "• <b>ᴜꜱᴀɢᴇ :</b> <code>/autoend on</code> | <code>/autoend off</code>"
    )


@app.on_message(filters.command("autoend") & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def auto_end_stream(_, message: Message):
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if arg in ("enable", "on", "1", "yes"):
        await autoend_on()
    elif arg in ("disable", "off", "0", "no"):
        await autoend_off()
    elif arg:
        cur = await is_autoend()
        return await message.reply_text(
            _autoend_text(cur),
            parse_mode=ParseMode.HTML,
            reply_markup=_autoend_markup(cur),
        )
    cur = await is_autoend()
    await message.reply_text(
        _autoend_text(cur),
        parse_mode=ParseMode.HTML,
        reply_markup=_autoend_markup(cur),
    )


@app.on_callback_query(filters.regex(r"^aend\|(0|1)$") & SUDOERS & ~BANNED_USERS)
@capture_callback_err
async def cb_autoend_toggle(_, cb: CallbackQuery):
    target = cb.data.endswith("|1")
    if target:
        await autoend_on()
    else:
        await autoend_off()
    cur = await is_autoend()
    await cb.answer(f"ᴀᴜᴛᴏᴇɴᴅ: {'ᴏɴ' if cur else 'ᴏꜰꜰ'}")
    try:
        await cb.edit_message_text(
            _autoend_text(cur),
            parse_mode=ParseMode.HTML,
            reply_markup=_autoend_markup(cur),
        )
    except Exception:
        pass
