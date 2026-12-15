# Authored By Certified Coders © 2025
import asyncio
from pyrogram import filters
from pyrogram.errors import FloodWait
from pyrogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    CallbackQuery,
)

from AnnieXMedia import app
from AnnieXMedia.utils.database import get_lang, set_lang
from AnnieXMedia.utils.decorators import ActualAdminCB, language, languageCB
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS
from strings import get_string, languages_present


def languages_keyboard(_):
    rows = []
    row = []

    for idx, code in enumerate(languages_present):
        row.append(
            InlineKeyboardButton(
                text=languages_present[code],
                callback_data=f"languages:{code}",
            )
        )
        if (idx + 1) % 2 == 0:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    rows.append(
        [
            InlineKeyboardButton(text=_["BACK_BUTTON"], callback_data="SETTINGS_PRIVATE_BACK"),
            InlineKeyboardButton(text=_["CLOSE_BUTTON"], callback_data="close"),
        ]
    )

    return InlineKeyboardMarkup(rows)


@app.on_message(filters.command(["lang", "setlang", "language"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def langs_command(client, message: Message, _):
    keyboard = languages_keyboard(_)
    try:
        await message.reply_text(_["lang_1"], reply_markup=keyboard)
    except FloodWait as e:
        await asyncio.sleep(min(int(e.value), 60))
        try:
            await message.reply_text(_["lang_1"], reply_markup=keyboard)
        except Exception:
            pass


@app.on_callback_query(filters.regex(r"^(?:LG|LANGUAGE_SETTINGS)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def languagecb(client, CallbackQuery: CallbackQuery, _):
    try:
        await CallbackQuery.answer()
    except Exception:
        pass
    if not CallbackQuery.message:
        return
    keyboard = languages_keyboard(_)
    try:
        await CallbackQuery.edit_message_reply_markup(reply_markup=keyboard)
    except FloodWait as e:
        await asyncio.sleep(min(int(e.value), 60))
        try:
            await CallbackQuery.edit_message_reply_markup(reply_markup=keyboard)
        except Exception:
            pass
    except Exception:
        pass


@app.on_callback_query(filters.regex(r"^languages:(.+)$") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def language_markup(client, CallbackQuery: CallbackQuery, _):
    if not CallbackQuery.message:
        return await CallbackQuery.answer()
    lang_code = CallbackQuery.data.split(":", 1)[1]
    if lang_code not in languages_present:
        return await CallbackQuery.answer(_["lang_3"], show_alert=True)
    old_lang = await get_lang(CallbackQuery.message.chat.id)
    if str(old_lang) == str(lang_code):
        return await CallbackQuery.answer(_["lang_4"], show_alert=True)

    try:
        _new = get_string(lang_code)
    except Exception:
        _fallback = get_string(old_lang)
        return await CallbackQuery.answer(_fallback["lang_3"], show_alert=True)

    try:
        await set_lang(CallbackQuery.message.chat.id, lang_code)
    except Exception:
        return await CallbackQuery.answer(_["lang_3"], show_alert=True)

    await CallbackQuery.answer(_new["lang_2"], show_alert=True)
    keyboard = languages_keyboard(_new)
    try:
        await CallbackQuery.edit_message_reply_markup(reply_markup=keyboard)
    except FloodWait as e:
        await asyncio.sleep(min(int(e.value), 60))
        try:
            await CallbackQuery.edit_message_reply_markup(reply_markup=keyboard)
        except Exception:
            pass
    except Exception:
        pass
