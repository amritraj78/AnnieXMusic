# Authored By Certified Coders © 2025
"""Per-group Voice Chat video resolution controller (/vquality [auto|480p|720p])."""
import contextlib
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.utils.database import get_cmode, get_video_quality, set_video_quality
from AnnieXMedia.utils.decorators import AdminActual
from AnnieXMedia.utils.decorators.admins import ActualAdminCB
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.tuning import LOW_RESOURCE_HOST
from config import BANNED_USERS

_MODE_LABELS = {
    "auto": "Auto (480p Low-CPU / 720p)",
    "480p": "480p SD (Zero-Lag)",
    "720p": "720p HD",
}


def _vquality_markup(chat_id: int, current: str, _) -> InlineKeyboardMarkup:
    rows = []
    for key, label in (("auto", "🤖 ᴀᴜᴛᴏ"), ("480p", "⚡ 480ᴘ sᴅ"), ("720p", "🎬 720ᴘ ʜᴅ")):
        mark = " ✅" if key == current else ""
        rows.append(
            InlineKeyboardButton(
                text=f"{label}{mark}",
                callback_data=f"vq_set|{chat_id}|{key}",
            )
        )
    return InlineKeyboardMarkup(
        [
            rows,
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton(text=_["CLOSE_BUTTON"], callback_data="close"),
            ],
        ]
    )


@app.on_message(filters.command(["vquality", "cvquality"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminActual
async def cmd_vquality(cli, message: Message, _):
    """View or update per-group VC video resolution preset."""
    cmd = (message.command[0] if message.command else "").lower()
    chat_id = (await get_cmode(message.chat.id)) if cmd.startswith("c") else message.chat.id
    if chat_id is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if arg in ("auto", "480p", "480", "sd", "720p", "720", "hd"):
        norm = "480p" if arg in ("480p", "480", "sd") else ("720p" if arg in ("720p", "720", "hd") else "auto")
        try:
            saved = await StreamController.apply_video_quality(chat_id, norm)
        except Exception:
            saved = await set_video_quality(chat_id, norm)
        eff = "480p SD" if (saved == "480p" or (saved == "auto" and LOW_RESOURCE_HOST)) else "720p HD"
        return await message.reply_text(
            f"🎬 <b>ᴠɪᴅᴇᴏ ǫᴜᴀʟɪᴛʏ ᴜᴘᴅᴀᴛᴇᴅ :</b> <code>{saved.upper()}</code>\n"
            f"• <b>ᴀᴄᴛɪᴠᴇ ᴏᴜᴛᴘᴜᴛ :</b> <code>{eff}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )

    cur = await get_video_quality(chat_id)
    eff = "480p SD" if (cur == "480p" or (cur == "auto" and LOW_RESOURCE_HOST)) else "720p HD"
    return await message.reply_text(
        f"🎬 <b>ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴠɪᴅᴇᴏ ǫᴜᴀʟɪᴛʏ</b>\n\n"
        f"• <b>ᴘʀᴇsᴇᴛ :</b> <code>{_MODE_LABELS.get(cur, cur)}</code>\n"
        f"• <b>ᴀᴄᴛɪᴠᴇ ᴏᴜᴛᴘᴜᴛ :</b> <code>{eff}</code>\n\n"
        "<i>ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ sᴡɪᴛᴄʜ ᴘʀᴇsᴇᴛ ғᴏʀ /vplay :</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=_vquality_markup(chat_id, cur, _),
    )


@app.on_callback_query(filters.regex(r"^vq_set\|") & ~BANNED_USERS)
@capture_callback_err
@ActualAdminCB
async def cb_vquality_set(client, callback: CallbackQuery, _):
    if not callback.message or not callback.message.chat:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    try:
        target_cid = int(parts[1])
    except ValueError:
        return await callback.answer("Invalid chat target.", show_alert=True)
    mode = parts[2].lower()
    if mode not in _MODE_LABELS:
        return await callback.answer("Invalid preset.", show_alert=True)

    allowed = {callback.message.chat.id}
    cmode_id = await get_cmode(callback.message.chat.id)
    if cmode_id:
        allowed.add(cmode_id)
    if target_cid not in allowed:
        return await callback.answer("Unauthorized chat control.", show_alert=True)

    await callback.answer(f"Applying {mode.upper()}...")
    try:
        saved = await StreamController.apply_video_quality(target_cid, mode)
    except Exception:
        saved = await set_video_quality(target_cid, mode)
    eff = "480p SD" if (saved == "480p" or (saved == "auto" and LOW_RESOURCE_HOST)) else "720p HD"
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            f"🎬 <b>ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴠɪᴅᴇᴏ ǫᴜᴀʟɪᴛʏ</b>\n\n"
            f"• <b>ᴘʀᴇsᴇᴛ :</b> <code>{_MODE_LABELS.get(saved, saved)}</code>\n"
            f"• <b>ᴀᴄᴛɪᴠᴇ ᴏᴜᴛᴘᴜᴛ :</b> <code>{eff}</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_vquality_markup(target_cid, saved, _),
        )
