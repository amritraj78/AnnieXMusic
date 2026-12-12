# Authored By Certified Coders © 2025
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import add_off, add_on, is_on_off
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS


def _logger_markup(cur: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⚡ ᴇɴᴀʙʟᴇ", callback_data="logtog|1"),
                InlineKeyboardButton("⛔ ᴅɪꜱᴀʙʟᴇᴅ" if not cur else "⏸ ᴅɪꜱᴀʙʟᴇ", callback_data="logtog|0"),
            ],
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close"),
            ],
        ]
    )


def _logger_text(cur: bool) -> str:
    lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
    return (
        f"🧾 <b>ᴀᴄᴛɪᴠɪᴛʏ ʟᴏɢɢᴇʀ :</b> <code>{lbl}</code>\n"
        "<i>ꜱᴇɴᴅꜱ ᴘʟᴀʏ &amp; ꜱᴛᴀʀᴛ ʟᴏɢꜱ ᴛᴏ ᴛʜᴇ ᴄᴏɴꜰɪɢᴜʀᴇᴅ ʟᴏɢ ɢʀᴏᴜᴘ.</i>\n\n"
        "• <b>ᴜꜱᴀɢᴇ :</b> <code>/logger on</code> | <code>/logger off</code>"
    )


@app.on_message(filters.command(["logger"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def logger(client, message, _):
    state = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if state in ("enable", "on", "1", "yes"):
        await add_on(2)
    elif state in ("disable", "off", "0", "no"):
        await add_off(2)
    cur = await is_on_off(2)
    await message.reply_text(
        _logger_text(cur),
        parse_mode=ParseMode.HTML,
        reply_markup=_logger_markup(cur),
    )


@app.on_callback_query(filters.regex(r"^logtog\|(0|1)$") & SUDOERS & ~BANNED_USERS)
@capture_callback_err
async def cb_logger_toggle(_, cb: CallbackQuery):
    target = cb.data.endswith("|1")
    if target:
        await add_on(2)
    else:
        await add_off(2)
    cur = await is_on_off(2)
    await cb.answer(f"ʟᴏɢɢᴇʀ: {'ᴏɴ' if cur else 'ᴏꜰꜰ'}")
    try:
        await cb.edit_message_text(
            _logger_text(cur),
            parse_mode=ParseMode.HTML,
            reply_markup=_logger_markup(cur),
        )
    except Exception:
        pass
