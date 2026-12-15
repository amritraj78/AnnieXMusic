# Authored By Certified Coders © 2025
"""Group & global audio/filter controls with 1-tap inline buttons."""
import html
from typing import Awaitable, Callable

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.plugins.tools.livecaption import (
    start_auto_live_caption_if_enabled,
    stop_live_caption,
)
from AnnieXMedia.utils.database import (
    get_authuser_names,
    get_blocked_words,
    get_cmode,
    get_global_auto_prefs,
    is_active_chat,
    is_autoadmin_sync,
    is_autodj,
    is_autolevel,
    is_autolyrics,
    is_autotrim,
    is_clean_mode,
    is_clean_player,
    is_welcome_song,
    set_autodj,
    set_autolevel,
    set_autolyrics,
    set_autotrim,
    set_blocked_words,
    set_clean_mode,
    set_clean_player,
    set_global_auto_pref,
    set_welcome_song,
)
from AnnieXMedia.utils.decorators.language import language, languageCB
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.exceptions import AssistantErr
from AnnieXMedia.utils.formatters import int_to_alpha
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


async def _is_group_admin_or_auth(chat_id: int, message_or_cb) -> bool:
    """Allow SUDOERS, anonymous group admins, group admins/owner, or /auth users."""
    msg = message_or_cb.message if isinstance(message_or_cb, CallbackQuery) else message_or_cb
    uid = message_or_cb.from_user.id if message_or_cb.from_user else 0
    if uid and uid in SUDOERS:
        return True
    if msg and msg.sender_chat and msg.chat and msg.sender_chat.id == msg.chat.id:
        return await is_autoadmin_sync()
    if not uid or not chat_id or chat_id >= 0:
        return False
    orig_cid = msg.chat.id if msg and msg.chat else chat_id
    try:
        member = await app.get_chat_member(orig_cid, uid)
        if member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR):
            return True
    except Exception:
        pass
    try:
        token = await int_to_alpha(uid)
        if token in await get_authuser_names(orig_cid):
            return True
    except Exception:
        pass
    return False


async def _apply_autolevel(cid: int, val: bool) -> bool:
    try:
        cfg = await StreamController.apply_audio_settings(cid, autolevel=val)
        return bool(cfg.get("autolevel"))
    except Exception:
        return await set_autolevel(cid, val)


async def _apply_autotrim(cid: int, val: bool) -> bool:
    try:
        cfg = await StreamController.apply_audio_settings(cid, trim=val)
        return bool(cfg.get("trim"))
    except Exception:
        return await set_autotrim(cid, val)


async def _apply_autolyrics(cid: int, val: bool, orig_cid: int = 0) -> bool:
    saved = await set_autolyrics(cid, val)
    if saved:
        try:
            cur_q = db.get(cid)
            if cur_q and isinstance(cur_q[0], dict) and await is_active_chat(cid):
                await start_auto_live_caption_if_enabled(orig_cid or cid, cid, cur_q[0])
        except Exception:
            pass
    else:
        stop_live_caption(cid)
    return saved


_AUDIOMOD_SPECS = {
    "autolevel": (
        "ᴀᴜᴛᴏ ʟᴏᴜᴅɴᴇꜱꜱ ʟᴇᴠᴇʟᴇʀ",
        "ʙᴀʟᴀɴᴄᴇꜱ ǫᴜɪᴇᴛ &amp; ʟᴏᴜᴅ ꜱᴏɴɢꜱ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ɪɴ ᴠᴄ.",
        is_autolevel,
        _apply_autolevel,
        "autolevel",
    ),
    "autotrim": (
        "ᴀᴜᴛᴏ ꜱɪʟᴇɴᴄᴇ ᴛʀɪᴍ",
        "ꜱᴋɪᴘꜱ ᴅᴇᴀᴅ ɪɴᴛʀᴏ ꜱɪʟᴇɴᴄᴇ ᴀᴛ ꜱᴏɴɢ ꜱᴛᴀʀᴛ.",
        is_autotrim,
        _apply_autotrim,
        "autotrim",
    ),
    "autodj": (
        "ᴀɪ ᴅᴊ ᴠᴏɪᴄᴇ ʜᴏꜱᴛ",
        "ᴀɴɴᴏᴜɴᴄᴇꜱ ᴜᴘᴄᴏᴍɪɴɢ ʜɪᴛꜱ ᴡɪᴛʜ ᴅᴊ ᴠᴏɪᴄᴇ ᴄʟɪᴘꜱ.",
        is_autodj,
        set_autodj,
        "autodj",
    ),
    "cleanmode": (
        "ᴄʟᴇᴀɴ ᴍᴜꜱɪᴄ ꜰɪʟᴛᴇʀ",
        "ʙʟᴏᴄᴋꜱ ᴇᴀʀʀᴀᴘᴇ, 2+ ʜᴏᴜʀ ʟᴏᴏᴘꜱ &amp; ꜱᴘᴀᴍ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ.",
        is_clean_mode,
        set_clean_mode,
        "clean_mode",
    ),
    "welcomesong": (
        "ᴡᴇʟᴄᴏᴍᴇ ᴠᴄ ɢʀᴇᴇᴛɪɴɢ",
        "ɢʀᴇᴇᴛꜱ ɴᴇᴡ ᴍᴇᴍʙᴇʀꜱ ᴡʜᴇɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ɪꜱ ʟɪᴠᴇ.",
        is_welcome_song,
        set_welcome_song,
        "welcome_song",
    ),
    "cleanplayer": (
        "ᴄʟᴇᴀɴ ᴄʜᴀᴛ ᴘʟᴀʏᴇʀ",
        "ᴀᴜᴛᴏ-ᴅᴇʟᴇᴛᴇꜱ ᴏʟᴅ ɴᴏᴡ-ᴘʟᴀʏɪɴɢ ᴄᴀʀᴅꜱ ᴡʜᴇɴ ꜱᴏɴɢꜱ ᴄʜᴀɴɢᴇ.",
        is_clean_player,
        set_clean_player,
        "clean_player",
    ),
    "autolyrics": (
        "ᴀᴜᴛᴏ ʟɪᴠᴇ ꜱʏɴᴄᴇᴅ ʟʏʀɪᴄꜱ",
        "ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ꜱʜᴏᴡꜱ ᴛɪᴍᴇ-ꜱʏɴᴄᴇᴅ ʟʏʀɪᴄꜱ ᴡʜᴇɴ ᴠᴄ ꜱᴏɴɢꜱ ꜱᴛᴀʀᴛ.",
        is_autolyrics,
        _apply_autolyrics,
        "autolyrics",
    ),
}


def _mod_markup(key: str, target_cid: int, cur: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⚡ ᴇɴᴀʙʟᴇ",
                    callback_data=f"amod|{key}|{target_cid}|1",
                ),
                InlineKeyboardButton(
                    "⛔ ᴅɪꜱᴀʙʟᴇᴅ" if not cur else "⏸ ᴅɪꜱᴀʙʟᴇ",
                    callback_data=f"amod|{key}|{target_cid}|0",
                ),
            ],
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close"),
            ],
        ]
    )


def _mod_text(key: str, cmd_used: str, cur: bool, is_global: bool) -> str:
    title, desc, _, _, _ = _AUDIOMOD_SPECS[key]
    scope = "ɢʟᴏʙᴀʟ ᴅᴇꜰᴀᴜʟᴛ" if is_global else "ɢʀᴏᴜᴘ"
    state = "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
    return (
        f"🎛️ <b>{title}</b> (<code>{scope}</code>)\n"
        f"• <b>ꜱᴛᴀᴛᴜꜱ :</b> <code>{state}</code>\n"
        f"• <b>ᴜꜱᴀɢᴇ :</b> <code>/{cmd_used} on</code> | <code>off</code>\n\n"
        f"<i>{desc}</i>"
    )


async def _handle_audiomod_cmd(message: Message, _, key: str, *, channel_aware: bool = False) -> None:
    cmd = (message.command[0] if message.command else key).lower()
    is_priv = bool(message.chat and message.chat.type == ChatType.PRIVATE)
    uid = message.from_user.id if message.from_user else 0

    if is_priv:
        if uid not in SUDOERS:
            return await message.reply_text(
                "🎵 <b>ɢʀᴏᴜᴘ ᴀᴜᴅɪᴏ ᴄᴏɴᴛʀᴏʟꜱ :</b> ᴜꜱᴇ ᴛʜɪꜱ ᴄᴏᴍᴍᴀɴᴅ ɪɴꜱɪᴅᴇ ᴀ ɢʀᴏᴜᴘ.\n"
                "<i>ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ ꜰᴇᴀᴛᴜʀᴇꜱ ᴘᴇʀ ᴄʜᴀᴛ.</i>",
                parse_mode=ParseMode.HTML,
                reply_markup=close_markup(_),
            )
        target_cid = 0
        _, _, _, _, db_field = _AUDIOMOD_SPECS[key]
        arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
        if arg in ("on", "enable", "yes", "1"):
            await set_global_auto_pref(db_field, True)
        elif arg in ("off", "disable", "no", "0"):
            await set_global_auto_pref(db_field, False)
        elif arg:
            return await message.reply_text(
                f"❌ ᴜꜱᴇ <code>/{cmd} on</code> ᴏʀ <code>/{cmd} off</code>.",
                parse_mode=ParseMode.HTML,
            )
        gprefs = await get_global_auto_prefs()
        cur = bool(gprefs.get(db_field, True))
        return await message.reply_text(
            _mod_text(key, cmd, cur, is_global=True),
            parse_mode=ParseMode.HTML,
            reply_markup=_mod_markup(key, 0, cur),
        )

    if not await _is_group_admin_or_auth(message.chat.id, message):
        return await message.reply_text(_["admin_14"], reply_markup=close_markup(_))

    target_cid = (await get_cmode(message.chat.id)) if (channel_aware and cmd.startswith("c")) else message.chat.id
    if target_cid is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))

    _, _, getter, setter, _ = _AUDIOMOD_SPECS[key]
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if arg in ("on", "enable", "yes", "1"):
        target = True
    elif arg in ("off", "disable", "no", "0"):
        target = False
    elif not arg:
        cur = await getter(target_cid)
        return await message.reply_text(
            _mod_text(key, cmd, cur, is_global=False),
            parse_mode=ParseMode.HTML,
            reply_markup=_mod_markup(key, target_cid, cur),
        )
    else:
        return await message.reply_text(
            f"❌ ᴜꜱᴇ <code>/{cmd} on</code> ᴏʀ <code>/{cmd} off</code>.",
            parse_mode=ParseMode.HTML,
        )

    if key == "autolyrics":
        cur = await _apply_autolyrics(target_cid, target, orig_cid=message.chat.id)
    else:
        cur = await setter(target_cid, target)
    await message.reply_text(
        _mod_text(key, cmd, cur, is_global=False),
        parse_mode=ParseMode.HTML,
        reply_markup=_mod_markup(key, target_cid, cur),
    )


@app.on_callback_query(filters.regex(r"^amod\|([a-z]+)\|(-?\d+)\|(0|1)$") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def cb_audiomod_toggle(_, cb: CallbackQuery, _lang):
    parts = cb.data.split("|")
    if len(parts) != 4:
        return
    _, key, cid_s, val_s = parts
    spec = _AUDIOMOD_SPECS.get(key)
    if not spec:
        return await cb.answer("ᴜɴᴋɴᴏᴡɴ ꜱᴇᴛᴛɪɴɢ.", show_alert=True)
    target_cid = int(cid_s)
    target_val = val_s == "1"
    _, _, getter, setter, db_field = spec

    if target_cid == 0:
        uid = cb.from_user.id if cb.from_user else 0
        if uid not in SUDOERS:
            return await cb.answer("⛔ ᴏɴʟʏ ʙᴏᴛ ᴏᴡɴᴇʀ/ꜱᴜᴅᴏ ᴄᴀɴ ᴇᴅɪᴛ ɢʟᴏʙᴀʟ ᴅᴇꜰᴀᴜʟᴛꜱ.", show_alert=True)
        cur = await set_global_auto_pref(db_field, target_val)
        is_global = True
    else:
        if not cb.message or not cb.message.chat:
            return await cb.answer()
        orig_cid = cb.message.chat.id
        allowed_cids = {orig_cid}
        cmode_cid = await get_cmode(orig_cid)
        if cmode_cid:
            allowed_cids.add(cmode_cid)
        uid = cb.from_user.id if cb.from_user else 0
        if uid not in SUDOERS and target_cid not in allowed_cids:
            return await cb.answer("⛔ ᴜɴᴀᴜᴛʜᴏʀɪᴢᴇᴅ ᴄʜᴀᴛ ᴛᴀʀɢᴇᴛ.", show_alert=True)
        if not await _is_group_admin_or_auth(target_cid, cb):
            return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴏʀ ᴀᴜᴛʜ ᴜꜱᴇʀꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
        if key == "autolyrics":
            cur = await _apply_autolyrics(target_cid, target_val, orig_cid=orig_cid)
        else:
            cur = await setter(target_cid, target_val)
        is_global = False

    await cb.answer(f"{'✅ ᴇɴᴀʙʟᴇᴅ' if cur else '⛔ ᴅɪꜱᴀʙʟᴇᴅ'}")
    try:
        await cb.edit_message_text(
            _mod_text(key, key, cur, is_global=is_global),
            parse_mode=ParseMode.HTML,
            reply_markup=_mod_markup(key, target_cid, cur),
        )
    except Exception:
        pass


@app.on_message(filters.command(["autolevel", "normalize", "cautolevel"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_autolevel(cli, message: Message, _):
    """Toggle dynamic loudness normalization (dynaudnorm) in Voice Chat."""
    await _handle_audiomod_cmd(message, _, "autolevel", channel_aware=True)


@app.on_message(filters.command(["autotrim", "silencetrim", "cautotrim"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_autotrim(cli, message: Message, _):
    """Toggle leading silence trimming in Voice Chat playback."""
    await _handle_audiomod_cmd(message, _, "autotrim", channel_aware=True)


@app.on_message(filters.command(["autodj", "djvoice"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_autodj(cli, message: Message, _):
    """Toggle AI DJ voice intro transitions every 3 tracks."""
    await _handle_audiomod_cmd(message, _, "autodj")


@app.on_message(filters.command(["cleanmode", "cleanfilter"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_cleanmode(cli, message: Message, _):
    """Toggle spam/earrape/long-loop song filtering."""
    await _handle_audiomod_cmd(message, _, "cleanmode")


@app.on_message(filters.command(["welcomesong", "welcomevc"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_welcomesong(cli, message: Message, _):
    """Toggle VC lounge welcome shoutout when new members join."""
    await _handle_audiomod_cmd(message, _, "welcomesong")


@app.on_message(filters.command(["cleanplayer", "singlecard"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_cleanplayer(cli, message: Message, _):
    """Toggle auto-deleting previous Now Playing cards to keep group chat clean."""
    await _handle_audiomod_cmd(message, _, "cleanplayer")


@app.on_message(filters.command(["autolyrics", "cautolyrics"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_autolyrics(cli, message: Message, _):
    """Toggle automatic synced live lyrics ticker when tracks play in VC."""
    await _handle_audiomod_cmd(message, _, "autolyrics", channel_aware=True)


@app.on_message(filters.command(["blockword", "blockartist", "unblockword"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_blockword(cli, message: Message, _):
    """Manage per-group blocked song keywords or artist names."""
    orig_cid = message.chat.id
    if not await _is_group_admin_or_auth(orig_cid, message):
        return await message.reply_text(_["admin_14"], reply_markup=close_markup(_))
    cmd = message.command[0].lower()
    raw = (message.text or "").split(None, 1)
    arg = raw[1].strip().lower() if len(raw) > 1 else ""
    cur = await get_blocked_words(orig_cid)

    if not arg or arg == "list":
        words_txt = ", ".join(f"<code>{html.escape(w)}</code>" for w in cur) or "<i>ɴᴏɴᴇ</i>"
        return await message.reply_text(
            f"🚫 <b>ʙʟᴏᴄᴋᴇᴅ ᴀʀᴛɪꜱᴛꜱ / ᴋᴇʏᴡᴏʀᴅꜱ ({len(cur)}/25)</b>\n\n"
            f"• {words_txt}\n\n"
            "• <b>ᴜꜱᴀɢᴇ :</b> <code>/blockword &lt;ᴡᴏʀᴅ&gt;</code> · <code>/unblockword &lt;ᴡᴏʀᴅ&gt;</code> · <code>/blockword clear</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )

    if arg == "clear" and cmd != "unblockword":
        await set_blocked_words(orig_cid, [])
        return await message.reply_text("🧹 <b>ʙʟᴏᴄᴋᴇᴅ ᴋᴇʏᴡᴏʀᴅ ʟɪꜱᴛ ᴄʟᴇᴀʀᴇᴅ.</b>", parse_mode=ParseMode.HTML)

    if cmd == "unblockword":
        if arg not in cur:
            return await message.reply_text(f"ℹ️ <code>{html.escape(arg)}</code> ɴᴏᴛ ɪɴ ʙʟᴏᴄᴋʟɪꜱᴛ.", parse_mode=ParseMode.HTML)
        updated = await set_blocked_words(orig_cid, [w for w in cur if w != arg])
        return await message.reply_text(
            f"✅ <b>ʀᴇᴍᴏᴠᴇᴅ :</b> <code>{html.escape(arg)}</code> (<code>{len(updated)}</code> ʟᴇꜰᴛ).",
            parse_mode=ParseMode.HTML,
        )

    if len(cur) >= 25:
        return await message.reply_text("⚠️ <b>ᴍᴀx 25 ʙʟᴏᴄᴋᴇᴅ ᴡᴏʀᴅꜱ ᴘᴇʀ ɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)
    updated = await set_blocked_words(orig_cid, cur + [arg])
    return await message.reply_text(
        f"🚫 <b>ʙʟᴏᴄᴋᴇᴅ :</b> <code>{html.escape(arg[:40])}</code> (<code>{len(updated)}/25</code>).",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )
