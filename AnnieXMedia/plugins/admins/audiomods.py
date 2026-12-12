# Authored By Certified Coders © 2025
"""Group audio & filter controls: /autolevel, /autotrim, /autodj, /cleanmode, /blockword, /welcomesong."""
import html
from typing import Awaitable, Callable

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.utils.database import (
    get_blocked_words,
    get_cmode,
    is_autodj,
    is_autolevel,
    is_autolyrics,
    is_autotrim,
    is_clean_mode,
    is_clean_player,
    is_welcome_song,
    set_autodj,
    set_autolyrics,
    set_blocked_words,
    set_clean_mode,
    set_clean_player,
    set_welcome_song,
)
from AnnieXMedia.utils.decorators import AdminActual
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.exceptions import AssistantErr
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


async def _toggle_setting(
    message: Message,
    chat_id: int,
    _,
    *,
    title: str,
    desc: str,
    getter: Callable[[int], Awaitable[bool]],
    setter: Callable[[int, bool], Awaitable[bool]],
) -> None:
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    cur = await getter(chat_id)
    if arg in ("on", "enable", "yes", "1"):
        target = True
    elif arg in ("off", "disable", "no", "0"):
        target = False
    elif not arg:
        state = "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "❌ ᴅɪsᴀʙʟᴇᴅ"
        await message.reply_text(
            f"🎛️ <b>{title} :</b> <code>{state}</code>\n\n"
            f"• <b>ᴜsᴀɢᴇ :</b> <code>/{message.command[0].lower()} on</code> | <code>off</code>\n"
            f"<i>{desc}</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )
        return
    else:
        await message.reply_text(
            f"❌ ᴜsᴇ <code>/{message.command[0].lower()} on</code> ᴏʀ <code>off</code>.",
            parse_mode=ParseMode.HTML,
        )
        return

    saved = await setter(chat_id, target)
    lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if saved else "☑️ ᴅɪsᴀʙʟᴇᴅ"
    await message.reply_text(
        f"🎛️ <b>{title} {lbl}!</b>\n<i>{desc}</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )


@app.on_message(filters.command(["autolevel", "normalize", "cautolevel"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_autolevel(cli, message: Message, _):
    """Toggle dynamic loudness normalization (dynaudnorm) in Voice Chat."""
    cmd = (message.command[0] if message.command else "").lower()
    chat_id = (await get_cmode(message.chat.id)) if cmd.startswith("c") else message.chat.id
    if chat_id is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))

    async def _set_al(cid: int, val: bool) -> bool:
        try:
            cfg = await StreamController.apply_audio_settings(cid, autolevel=val)
            return bool(cfg.get("autolevel"))
        except AssistantErr as exc:
            await message.reply_text(f"⚠️ <code>{html.escape(str(exc))}</code>", parse_mode=ParseMode.HTML)
            return await is_autolevel(cid)

    await _toggle_setting(
        message,
        chat_id,
        _,
        title="ᴀᴜᴛᴏ ʟᴏᴜᴅɴᴇss ʟᴇᴠᴇʟᴇʀ",
        desc="ʙᴀʟᴀɴᴄᴇs ǫᴜɪᴇᴛ & ʟᴏᴜᴅ sᴏɴɢs ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ɪɴ ᴠᴄ.",
        getter=is_autolevel,
        setter=_set_al,
    )


@app.on_message(filters.command(["autotrim", "silencetrim", "cautotrim"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_autotrim(cli, message: Message, _):
    """Toggle leading silence trimming in Voice Chat playback."""
    cmd = (message.command[0] if message.command else "").lower()
    chat_id = (await get_cmode(message.chat.id)) if cmd.startswith("c") else message.chat.id
    if chat_id is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))

    async def _set_tr(cid: int, val: bool) -> bool:
        try:
            cfg = await StreamController.apply_audio_settings(cid, trim=val)
            return bool(cfg.get("trim"))
        except AssistantErr as exc:
            await message.reply_text(f"⚠️ <code>{html.escape(str(exc))}</code>", parse_mode=ParseMode.HTML)
            return await is_autotrim(cid)

    await _toggle_setting(
        message,
        chat_id,
        _,
        title="ᴀᴜᴛᴏ sɪʟᴇɴᴄᴇ ᴛʀɪᴍ",
        desc="sᴋɪᴘs ᴅᴇᴀᴅ ɪɴᴛʀᴏ sɪʟᴇɴᴄᴇ ᴀᴛ sᴏɴɢ sᴛᴀʀᴛ.",
        getter=is_autotrim,
        setter=_set_tr,
    )


@app.on_message(filters.command(["autodj", "djvoice"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_autodj(cli, message: Message, _):
    """Toggle AI DJ voice intro transitions every 3 tracks."""
    await _toggle_setting(
        message,
        message.chat.id,
        _,
        title="ᴀɪ ᴅᴊ ᴠᴏɪᴄᴇ ʜᴏsᴛ",
        desc="ᴀɴɴᴏᴜɴᴄᴇs ᴜᴘᴄᴏᴍɪɢ ʜɪᴛs ᴡɪᴛʜ ᴅᴊ ᴠᴏɪᴄᴇ ᴄʟɪᴘs.",
        getter=is_autodj,
        setter=set_autodj,
    )


@app.on_message(filters.command(["cleanmode", "cleanfilter"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_cleanmode(cli, message: Message, _):
    """Toggle spam/earrape/long-loop song filtering."""
    await _toggle_setting(
        message,
        message.chat.id,
        _,
        title="ᴄʟᴇᴀɴ ᴍᴜsɪᴄ ғɪʟᴛᴇʀ",
        desc="ʙʟᴏᴄᴋs ᴇᴀʀʀᴀᴘᴇ, 10-ʜᴏᴜʀ ʟᴏᴏᴘs & sᴘᴀᴍ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ.",
        getter=is_clean_mode,
        setter=set_clean_mode,
    )


@app.on_message(filters.command(["welcomesong", "welcomevc"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_welcomesong(cli, message: Message, _):
    """Toggle VC lounge welcome shoutout when new members join."""
    await _toggle_setting(
        message,
        message.chat.id,
        _,
        title="ᴡᴇʟᴄᴏᴍᴇ ᴠᴄ ɢʀᴇᴇᴛɪɴɢ",
        desc="ɢʀᴇᴇᴛs ɴᴇᴡ ᴍᴇᴍʙᴇʀs ᴡʜᴇɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ɪs ʟɪᴠᴇ.",
        getter=is_welcome_song,
        setter=set_welcome_song,
    )


@app.on_message(filters.command(["cleanplayer", "singlecard"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_cleanplayer(cli, message: Message, _):
    """Toggle auto-deleting previous Now Playing cards to keep group chat clean."""
    await _toggle_setting(
        message,
        message.chat.id,
        _,
        title="ᴄʟᴇᴀɴ ᴄʜᴀᴛ ᴘʟᴀʏᴇʀ",
        desc="ᴀᴜᴛᴏ-ᴅᴇʟᴇᴛᴇs ᴏʟᴅ ɴᴏᴡ-ᴘʟᴀʏɪɴɢ ᴄᴀʀᴅs ᴡʜᴇɴ sᴏɴɢs ᴄʜᴀɴɢᴇ.",
        getter=is_clean_player,
        setter=set_clean_player,
    )


@app.on_message(filters.command(["autolyrics", "cautolyrics"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_autolyrics(cli, message: Message, _):
    """Toggle automatic synced live lyrics ticker when tracks play in VC."""
    cmd = (message.command[0] if message.command else "").lower()
    target_cid = (await get_cmode(message.chat.id)) if cmd.startswith("c") else message.chat.id
    if target_cid is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))
    await _toggle_setting(
        message,
        target_cid,
        _,
        title="ᴀᴜᴛᴏ ʟɪᴠᴇ sʏɴᴄᴇᴅ ʟʏʀɪᴄs",
        desc="ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ sʜᴏᴡs ᴛɪᴍᴇ-sʏɴᴄᴇᴅ ʟʏʀɪᴄs ᴡʜᴇɴ ᴠᴄ sᴏɴɢs sᴛᴀʀᴛ.",
        getter=is_autolyrics,
        setter=set_autolyrics,
    )


@app.on_message(filters.command(["blockword", "blockartist", "unblockword"]) & filters.group & ~BANNED_USERS)
@capture_err
@AdminActual
async def cmd_blockword(cli, message: Message, _):
    """Manage per-group blocked song keywords or artist names."""
    orig_cid = message.chat.id
    cmd = message.command[0].lower()
    raw = (message.text or "").split(None, 1)
    arg = raw[1].strip().lower() if len(raw) > 1 else ""
    cur = await get_blocked_words(orig_cid)

    if not arg or arg == "list":
        words_txt = ", ".join(f"<code>{html.escape(w)}</code>" for w in cur) or "<i>ɴᴏɴᴇ</i>"
        return await message.reply_text(
            f"🚫 <b>ʙʟᴏᴄᴋᴇᴅ ᴀʀᴛɪsᴛs / ᴋᴇʏᴡᴏʀᴅs ({len(cur)}/25)</b>\n\n"
            f"• {words_txt}\n\n"
            "• <b>ᴜsᴀɢᴇ :</b> <code>/blockword &lt;word&gt;</code> · <code>/unblockword &lt;word&gt;</code> · <code>/blockword clear</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )

    if arg == "clear" and cmd != "unblockword":
        await set_blocked_words(orig_cid, [])
        return await message.reply_text("🧹 <b>ʙʟᴏᴄᴋᴇᴅ ᴋᴇʏᴡᴏʀᴅ ʟɪsᴛ ᴄʟᴇᴀʀᴇᴅ.</b>", parse_mode=ParseMode.HTML)

    if cmd == "unblockword":
        if arg not in cur:
            return await message.reply_text(f"ℹ️ <code>{html.escape(arg)}</code> ɴᴏᴛ ɪɴ ʙʟᴏᴄᴋʟɪsᴛ.", parse_mode=ParseMode.HTML)
        updated = await set_blocked_words(orig_cid, [w for w in cur if w != arg])
        return await message.reply_text(
            f"✅ <b>ʀᴇᴍᴏᴠᴇᴅ :</b> <code>{html.escape(arg)}</code> (<code>{len(updated)}</code> ʟᴇғᴛ).",
            parse_mode=ParseMode.HTML,
        )

    if len(cur) >= 25:
        return await message.reply_text("⚠️ <b>ᴍᴀx 25 ʙʟᴏᴄᴋᴇᴅ ᴡᴏʀᴅs ᴘᴇʀ ɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)
    updated = await set_blocked_words(orig_cid, cur + [arg])
    return await message.reply_text(
        f"🚫 <b>ʙʟᴏᴄᴋᴇᴅ :</b> <code>{html.escape(arg[:40])}</code> (<code>{len(updated)}/25</code>).",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )
