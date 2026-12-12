# Authored By Certified Coders © 2025
import contextlib
import html
from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.errors import MessageNotModified
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.utils.database import (
    add_nonadmin_chat,
    get_authuser,
    get_authuser_names,
    get_playmode,
    get_playtype,
    get_upvote_count,
    is_nonadmin_chat,
    is_skipmode,
    remove_nonadmin_chat,
    set_playmode,
    set_playtype,
    set_upvotes,
    skip_off,
    skip_on,
)
from AnnieXMedia.utils.decorators.admins import ActualAdminCB
from AnnieXMedia.utils.decorators.language import language, languageCB
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline.settings import (
    auth_users_markup,
    playmode_users_markup,
    setting_markup,
    vote_mode_markup,
)
from AnnieXMedia.utils.inline.start import private_panel
from config import BANNED_USERS, OWNER_ID


async def _edit_settings_panel(callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    if not callback.message:
        return
    try:
        if callback.message.photo or callback.message.video:
            await callback.edit_message_caption(caption=text, parse_mode=ParseMode.HTML, reply_markup=markup)
        else:
            await callback.edit_message_text(text=text, parse_mode=ParseMode.HTML, reply_markup=markup)
    except MessageNotModified:
        pass
    except Exception:
        pass


# ─── SETTINGS MESSAGE ──────────────────────────────────────────────

@app.on_message(filters.command(["settings", "setting"]) & filters.group & ~BANNED_USERS)
@capture_err
@language
async def settings_mar(client, message: Message, _):
    buttons = setting_markup(_)
    chat_title = html.escape(message.chat.title or "Group")
    await message.reply_text(
        _["setting_1"].format(app.mention, message.chat.id, chat_title),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(buttons),
    )


# ─── SETTINGS CALLBACK (HELPER) ─────────────────────────────────────

@app.on_callback_query(filters.regex(r"^SETTINGS_BACK$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def settings_cb(client, callback: CallbackQuery, _):
    if not callback.message or not callback.message.chat:
        return await callback.answer()
    with contextlib.suppress(Exception):
        await callback.answer(_["set_cb_5"])
    buttons = setting_markup(_)
    chat_title = html.escape(callback.message.chat.title or "Group")
    text = _["setting_1"].format(app.mention, callback.message.chat.id, chat_title)
    await _edit_settings_panel(callback, text, InlineKeyboardMarkup(buttons))


# ─── SETTINGS BACK (PRIVATE vs. GROUP) ──────────────────────────────

@app.on_callback_query(filters.regex(r"^SETTINGS_PRIVATE_BACK$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def settings_back_markup(client, callback: CallbackQuery, _):
    if not callback.message or not callback.message.chat:
        return await callback.answer()
    with contextlib.suppress(Exception):
        await callback.answer()

    if callback.message.chat.type == ChatType.PRIVATE:
        with contextlib.suppress(Exception):
            await app.resolve_peer(OWNER_ID)
        buttons = private_panel(_)
        text = _["start_2"].format(callback.from_user.mention if callback.from_user else "User", app.mention)
        return await _edit_settings_panel(callback, text, InlineKeyboardMarkup(buttons))
    buttons = setting_markup(_)
    chat_title = html.escape(callback.message.chat.title or "Group")
    text = _["setting_1"].format(app.mention, callback.message.chat.id, chat_title)
    return await _edit_settings_panel(callback, text, InlineKeyboardMarkup(buttons))

# ─── CALLBACK WITHOUT ADMIN RIGHTS ──────────────────────────────────

@app.on_callback_query(
    filters.regex(
        r"^(SEARCH_MODE_INFO|PLAY_TYPE_INFO|CHANNEL_MODE_INFO|AUTH_USERS_INFO|CURRENT_VOTE_INFO|VOTE_MODE_INFO|PLAYBACK_SETTINGS|AUTH_SETTINGS|VOTE_SETTINGS)$"
    ) & ~BANNED_USERS
)
@capture_callback_err
@languageCB
async def without_admin_rights(client, callback: CallbackQuery, _):
    command = callback.matches[0].group(1)
    if command == "SEARCH_MODE_INFO":
        try:
            return await callback.answer(_["setting_2"], show_alert=True)
        except Exception:
            return
    if command == "CHANNEL_MODE_INFO":
        try:
            return await callback.answer(_["setting_3"], show_alert=True)
        except Exception:
            return
    if command == "PLAY_TYPE_INFO":
        try:
            return await callback.answer(_["setting_6"], show_alert=True)
        except Exception:
            return
    if command == "AUTH_USERS_INFO":
        try:
            return await callback.answer(_["setting_3"], show_alert=True)
        except Exception:
            return
    if command == "VOTE_MODE_INFO":
        try:
            return await callback.answer(_["setting_8"], show_alert=True)
        except Exception:
            return
    if command == "CURRENT_VOTE_INFO":
        current = await get_upvote_count(callback.message.chat.id)
        try:
            return await callback.answer(_["setting_9"].format(current), show_alert=True)
        except Exception:
            return
    if command == "PLAYBACK_SETTINGS":
        try:
            await callback.answer(_["set_cb_2"], show_alert=True)
        except Exception:
            pass
        playmode = await get_playmode(callback.message.chat.id)
        Direct = True if playmode == "Direct" else None
        is_non_admin = await is_nonadmin_chat(callback.message.chat.id)
        Group = True if not is_non_admin else None
        playty = await get_playtype(callback.message.chat.id)
        Playtype = None if playty == "Everyone" else True
        buttons = playmode_users_markup(_, Direct, Group, Playtype)
    if command == "AUTH_SETTINGS":
        with contextlib.suppress(Exception):
            await callback.answer(_["set_cb_1"], show_alert=True)
        is_non_admin = await is_nonadmin_chat(callback.message.chat.id)
        buttons = auth_users_markup(_, True) if not is_non_admin else auth_users_markup(_)
        chat_title = html.escape(callback.message.chat.title or "Group")
        text = _["setting_1"].format(app.mention, callback.message.chat.id, chat_title)
        return await _edit_settings_panel(callback, text, InlineKeyboardMarkup(buttons))
    if command == "VOTE_SETTINGS":
        with contextlib.suppress(Exception):
            await callback.answer()
        mode = await is_skipmode(callback.message.chat.id)
        current = await get_upvote_count(callback.message.chat.id)
        buttons = vote_mode_markup(_, current, mode)
    try:
        return await callback.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(buttons))
    except MessageNotModified:
        return

# ─── VOTE COUNT ADJUSTMENT ──────────────────────────────────────────

@app.on_callback_query(filters.regex(r"^(INCREASE_VOTE_COUNT|DECREASE_VOTE_COUNT)$") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def vote_count_adjust(client, callback: CallbackQuery, _):
    command = callback.matches[0].group(1)

    if not await is_skipmode(callback.message.chat.id):
        return await callback.answer(_["setting_10"], show_alert=True)

    current = await get_upvote_count(callback.message.chat.id)
    alert_msg = None
    if command == "DECREASE_VOTE_COUNT":
        final = current - 2
        if final < 2:
            final = 2
            alert_msg = _["setting_11"]
        await set_upvotes(callback.message.chat.id, final)
    else:  # INCREASE_VOTE_COUNT
        final = current + 2
        if final > 15:
            final = 15
            alert_msg = _["setting_12"]
        await set_upvotes(callback.message.chat.id, final)

    with contextlib.suppress(Exception):
        await callback.answer(alert_msg, show_alert=bool(alert_msg))

    buttons = vote_mode_markup(_, final, True)
    with contextlib.suppress(MessageNotModified):
        return await callback.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(buttons))

# ─── PLAYMODE / PLAYTYPE CHANGE ─────────────────────────────────────

@app.on_callback_query(
    filters.regex(r"^(TOGGLE_SEARCH_MODE|TOGGLE_CHANNEL_MODE|TOGGLE_PLAY_TYPE)$") & ~BANNED_USERS
)
@capture_callback_err
@ActualAdminCB
async def playmode_ans(client, callback: CallbackQuery, _):
    command = callback.matches[0].group(1)

    if command == "TOGGLE_CHANNEL_MODE":
        with contextlib.suppress(Exception):
            await callback.answer(_["set_cb_3"], show_alert=True)
        is_non_admin = await is_nonadmin_chat(callback.message.chat.id)
        if not is_non_admin:
            await add_nonadmin_chat(callback.message.chat.id)
            Group = None
        else:
            await remove_nonadmin_chat(callback.message.chat.id)
            Group = True
        playmode = await get_playmode(callback.message.chat.id)
        Direct = True if playmode == "Direct" else None
        playty = await get_playtype(callback.message.chat.id)
        Playtype = None if playty == "Everyone" else True
        buttons = playmode_users_markup(_, Direct, Group, Playtype)

    elif command == "TOGGLE_SEARCH_MODE":
        with contextlib.suppress(Exception):
            await callback.answer(_["set_cb_3"], show_alert=True)
        playmode = await get_playmode(callback.message.chat.id)
        if playmode == "Direct":
            await set_playmode(callback.message.chat.id, "Inline")
            Direct = None
        else:
            await set_playmode(callback.message.chat.id, "Direct")
            Direct = True
        is_non_admin = await is_nonadmin_chat(callback.message.chat.id)
        Group = True if not is_non_admin else None
        playty = await get_playtype(callback.message.chat.id)
        Playtype = None if playty == "Everyone" else True
        buttons = playmode_users_markup(_, Direct, Group, Playtype)

    elif command == "TOGGLE_PLAY_TYPE":
        with contextlib.suppress(Exception):
            await callback.answer(_["set_cb_3"], show_alert=True)
        playty = await get_playtype(callback.message.chat.id)
        if playty == "Everyone":
            await set_playtype(callback.message.chat.id, "Admin")
            Playtype = True
        else:
            await set_playtype(callback.message.chat.id, "Everyone")
            Playtype = None
        playmode = await get_playmode(callback.message.chat.id)
        Direct = True if playmode == "Direct" else None
        is_non_admin = await is_nonadmin_chat(callback.message.chat.id)
        Group = True if not is_non_admin else None
        buttons = playmode_users_markup(_, Direct, Group, Playtype)

    with contextlib.suppress(MessageNotModified):
        return await callback.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(buttons))

# ─── AUTH USERS (AUTH / AUTHLIST) ─────────────────────────────────────

@app.on_callback_query(filters.regex(r"^(TOGGLE_AUTH_MODE|VIEW_AUTH_USERS)$") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def authusers_mar(client, callback: CallbackQuery, _):
    command = callback.matches[0].group(1)

    if command == "VIEW_AUTH_USERS":
        _authusers = await get_authuser_names(callback.message.chat.id)
        if not _authusers:
            with contextlib.suppress(Exception):
                return await callback.answer(_["setting_4"], show_alert=True)
            return
        with contextlib.suppress(Exception):
            await callback.answer(_["set_cb_4"], show_alert=True)
        notes_data = []
        user_ids = []
        for note in _authusers:
            _note = await get_authuser(callback.message.chat.id, note)
            if not isinstance(_note, dict):
                continue
            uid = _note.get("auth_user_id")
            if uid:
                notes_data.append(_note)
                user_ids.append(uid)
        users_map = {}
        for i in range(0, len(user_ids), 100):
            with contextlib.suppress(Exception):
                fetched = await app.get_users(user_ids[i : i + 100])
                if not isinstance(fetched, list):
                    fetched = [fetched]
                for u in fetched:
                    if u:
                        users_map[u.id] = u
        counter = 0
        msg = _["auth_7"].format(html.escape(callback.message.chat.title or "Chat"))
        for _note in notes_data:
            user_id = _note.get("auth_user_id")
            user_obj = users_map.get(user_id)
            if not user_obj:
                continue
            counter += 1
            user_name = html.escape(str(user_obj.first_name or "User"))
            admin_id = _note.get("admin_id")
            admin_name = html.escape(str(_note.get("admin_name") or "Admin"))
            entry = f"{counter}➤ {user_name}[<code>{user_id}</code>]\n   {_['auth_8']} {admin_name}[<code>{admin_id}</code>]\n\n"
            if len(msg) + len(entry) > 3950:
                msg += "<i>...list truncated</i>"
                break
            msg += entry
        upl = InlineKeyboardMarkup(
            [[
                InlineKeyboardButton(text=_["BACK_BUTTON"], callback_data="AUTH_SETTINGS"),
                InlineKeyboardButton(text=_["CLOSE_BUTTON"], callback_data="close")
            ]]
        )
        return await _edit_settings_panel(callback, msg, upl)
    
    try:
        await callback.answer(_["set_cb_3"], show_alert=True)
    except Exception:
        pass
    
    buttons = auth_users_markup(_)
    if command == "TOGGLE_AUTH_MODE":
        is_non_admin = await is_nonadmin_chat(callback.message.chat.id)
        if not is_non_admin:
            await add_nonadmin_chat(callback.message.chat.id)
            buttons = auth_users_markup(_)
        else:
            await remove_nonadmin_chat(callback.message.chat.id)
            buttons = auth_users_markup(_, True)
    
    try:
        return await callback.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(buttons))
    except MessageNotModified:
        return

# ─── VOTE MODE CHANGE ────────────────────────────────────────────────

@app.on_callback_query(filters.regex(r"^TOGGLE_VOTE_MODE$") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def vote_change(client, callback: CallbackQuery, _):
    try:
        await callback.answer(_["set_cb_3"], show_alert=True)
    except Exception:
        pass
    
    mod = None
    if await is_skipmode(callback.message.chat.id):
        await skip_off(callback.message.chat.id)
    else:
        mod = True
        await skip_on(callback.message.chat.id)
    
    current = await get_upvote_count(callback.message.chat.id)
    buttons = vote_mode_markup(_, current, mod)
    
    try:
        return await callback.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(buttons))
    except MessageNotModified:
        return
