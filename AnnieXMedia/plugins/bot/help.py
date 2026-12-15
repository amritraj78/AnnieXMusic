# Authored By Certified Coders © 2025
import html
import re
from typing import Union

from pyrogram import Client, filters, types
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import InlineKeyboardMarkup, LinkPreviewOptions, Message

from AnnieXMedia import app
from AnnieXMedia.utils.database import get_lang
from AnnieXMedia.utils.decorators.language import LanguageStart, languageCB
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline.help import (
    action_sub_menu,
    first_page,
    help_back_markup,
    private_help_panel,
    role_page,
    second_page,
)
from AnnieXMedia.utils.inline.start import private_panel, start_panel
from config import BANNED_USERS, HELP_IMG_URL, SUPPORT_CHAT
from strings import get_string, helpers

# ────────────────────────────────────────────────  /help entrypoints ──

async def _safe_help_edit(cb: types.CallbackQuery, text: str, reply_markup=None):
    try:
        await cb.answer()
    except Exception:
        pass
    msg = cb.message
    if msg and (msg.photo or msg.video):
        if len(text) <= 1024:
            try:
                return await cb.edit_message_caption(
                    caption=text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=reply_markup,
                )
            except Exception:
                pass
        try:
            await app.send_message(
                msg.chat.id,
                text=text[:4096],
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
            return
        except Exception:
            return
    try:
        return await cb.edit_message_text(
            text=text[:4096],
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
    except Exception:
        pass


@app.on_message(filters.command(["help"]) & filters.private & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@app.on_callback_query(filters.regex(r"^open_help$") & ~BANNED_USERS)
@LanguageStart
async def helper_private(client: Client, update: Union[Message, types.CallbackQuery], _):
    is_cb = isinstance(update, types.CallbackQuery)
    user_id = update.from_user.id if update.from_user else 0
    language = await get_lang(user_id)
    _ = get_string(language)

    keyboard = first_page(_)
    caption = _["help_1"].format(html.escape(SUPPORT_CHAT))

    if is_cb:
        try:
            await update.answer()
        except Exception:
            pass
        await _safe_help_edit(update, caption, reply_markup=keyboard)
    else:
        try:
            await update.delete()
        except Exception:
            pass
        try:
            await update.reply_photo(
                photo=HELP_IMG_URL,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )
        except Exception:
            await update.reply_text(
                text=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )

# ────────────────────────────────────────────────  group /help notice ─

@app.on_message(filters.command(["help"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@LanguageStart
async def help_com_group(client: Client, message: Message, _):
    keyboard = private_help_panel(_)
    await message.reply_text(
        _["help_2"],
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(keyboard),
        link_preview_options=LinkPreviewOptions(is_disabled=True)
    )

# ────────────────────────────────────────────────  main help buttons ──

@app.on_callback_query(filters.regex(r"^help_callback hb(\d+)_(p\d+|r(?:members|admins|owner))$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def helper_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    match = re.match(r"^help_callback hb(\d+)_(p\d+|r(?:members|admins|owner))$", CallbackQuery.data)
    if not match:
        return await CallbackQuery.answer("Invalid callback.", show_alert=True)

    number = int(match.group(1))
    origin_tok = match.group(2)
    origin = origin_tok[1:] if origin_tok.startswith("p") else origin_tok

    #── Action (1) gets its own sub-menu
    if number == 1:
        await _safe_help_edit(
            CallbackQuery,
            _["S_B_M"],
            reply_markup=action_sub_menu(_, origin),
        )
        return

    #── All other categories
    help_text = getattr(helpers, f"HELP_{number}", None)
    if not help_text:
        return await CallbackQuery.answer("Invalid help topic.", show_alert=True)

    await _safe_help_edit(
        CallbackQuery,
        help_text,
        reply_markup=help_back_markup(_, origin),
    )

# ─────────────────────────────────────────  pagination callbacks ─────

_ROLE_TITLES = {
    "members": "👥 <b>ᴍᴇᴍʙᴇʀ ᴄᴏᴍᴍᴀɴᴅꜱ</b> — ᴍᴜꜱɪᴄ, ᴍɪɴɪ ᴀᴘᴘ, ɢᴀᴍᴇꜱ &amp; ꜰᴜɴ ᴛᴏᴏʟꜱ",
    "admins": "🛡️ <b>ᴀᴅᴍɪɴ ᴄᴏᴍᴍᴀɴᴅꜱ</b> — ᴍᴏᴅᴇʀᴀᴛɪᴏɴ, ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴄᴏɴᴛʀᴏʟꜱ &amp; ɢʀᴏᴜᴘ ᴛᴏᴏʟꜱ",
    "owner": "👑 <b>ᴏᴡɴᴇʀ &amp; ꜱᴜᴅᴏ ᴄᴏᴍᴍᴀɴᴅꜱ</b> — ɢʟᴏʙᴀʟ ᴄᴏɴᴛʀᴏʟꜱ, ʟᴏɢꜱ &amp; ꜱᴇʟꜰ-ʜᴇᴀʟ",
}


@app.on_callback_query(filters.regex(r"^help_role:(members|admins|owner)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def help_role_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    role_key = CallbackQuery.data.split(":", 1)[1]
    await _safe_help_edit(
        CallbackQuery,
        _ROLE_TITLES.get(role_key, _["help_1"].format(html.escape(SUPPORT_CHAT))),
        reply_markup=role_page(_, role_key),
    )

@app.on_callback_query(filters.regex(r"^help_next_(\d+)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def help_next_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    if CallbackQuery.data == "help_next_2":
        await _safe_help_edit(
            CallbackQuery,
            _["help_1"].format(html.escape(SUPPORT_CHAT)),
            reply_markup=second_page(_),
        )
    else:
        await CallbackQuery.answer("No more pages.", show_alert=True)

@app.on_callback_query(filters.regex(r"^help_prev_(\d+)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def help_prev_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    if CallbackQuery.data == "help_prev_1":
        await _safe_help_edit(
            CallbackQuery,
            _["help_1"].format(html.escape(SUPPORT_CHAT)),
            reply_markup=first_page(_),
        )
    else:
        await CallbackQuery.answer("No previous page.", show_alert=True)

@app.on_callback_query(filters.regex(r"^help_back_(.+)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def help_back_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    page = CallbackQuery.data.split("help_back_", 1)[-1]
    caption = _["help_1"].format(html.escape(SUPPORT_CHAT))
    if page in ("1", "p1"):
        keyboard = first_page(_)
    elif page in ("2", "p2"):
        keyboard = second_page(_)
    elif page in ("rmembers", "radmins", "rowner"):
        role_key = page[1:]
        caption = _ROLE_TITLES.get(role_key, caption)
        keyboard = role_page(_, role_key)
    else:
        return await CallbackQuery.answer("Invalid page.", show_alert=True)

    await _safe_help_edit(
        CallbackQuery,
        caption,
        reply_markup=keyboard,
    )

# ────────────────────────────────────────  sub-topic buttons (Action) ─

@app.on_callback_query(filters.regex(r"^action_prom_(.+)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def action_prom_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    origin = CallbackQuery.data.split("action_prom_", 1)[-1] or "1"
    await _safe_help_edit(
        CallbackQuery,
        helpers.HELP_1_PROMO,
        reply_markup=help_back_markup(_, origin),
    )

@app.on_callback_query(filters.regex(r"^action_pun_(.+)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def action_pun_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    origin = CallbackQuery.data.split("action_pun_", 1)[-1] or "1"
    await _safe_help_edit(
        CallbackQuery,
        helpers.HELP_1_PUNISH,
        reply_markup=help_back_markup(_, origin),
    )

# ────────────────────────────────────────────────  back to start panel ─

@app.on_callback_query(filters.regex(r"^back_to_main$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def back_to_main_cb(client: Client, CallbackQuery: types.CallbackQuery, _):
    is_priv = bool(CallbackQuery.message and CallbackQuery.message.chat.type == ChatType.PRIVATE)
    out = private_panel(_) if is_priv else start_panel(_)
    user_mention = CallbackQuery.from_user.mention if CallbackQuery.from_user else "User"
    if is_priv:
        txt = _["start_2"].format(user_mention, app.mention)
    else:
        import time
        from AnnieXMedia.misc import _boot_
        from AnnieXMedia.utils.formatters import get_readable_time

        txt = _["start_1"].format(app.mention, get_readable_time(max(1, int(time.time() - _boot_))))
    await _safe_help_edit(
        CallbackQuery,
        txt,
        reply_markup=InlineKeyboardMarkup(out),
    )
