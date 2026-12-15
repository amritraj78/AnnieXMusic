# Authored By Certified Coders © 2025
"""Fair DJ Queue Limits (/fairqueue) and DJ Request Approval Mode (/requestmode)."""
import contextlib
import html
import time
import uuid
from typing import Any, Dict, Optional

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import (
    get_cmode,
    get_fairqueue_limit,
    get_lang,
    is_active_chat,
    is_request_mode,
    set_fairqueue_limit,
    set_request_mode,
)
from AnnieXMedia.utils.decorators import AdminActual
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.stream.stream import stream
from config import BANNED_USERS
from strings import get_string

_PENDING_REQUESTS: Dict[str, Dict[str, Any]] = {}
_REQ_TTL_SEC = 1800.0


def prune_pending_requests() -> int:
    """Drop expired DJ requests to keep memory bounded."""
    now = time.time()
    removed = 0
    for k in list(_PENDING_REQUESTS.keys()):
        if (now - float(_PENDING_REQUESTS[k].get("created_at") or 0)) > _REQ_TTL_SEC:
            _PENDING_REQUESTS.pop(k, None)
            removed += 1
    while len(_PENDING_REQUESTS) > 256:
        _PENDING_REQUESTS.pop(next(iter(_PENDING_REQUESTS)), None)
        removed += 1
    return removed


async def maybe_submit_dj_request(
    *,
    vc_chat_id: int,
    original_chat_id: int,
    user_id: int,
    user_name: str,
    details: dict,
    streamtype: str,
    video: bool = False,
    spotify: bool = False,
    forceplay: bool = False,
    extra: Optional[dict] = None,
) -> Optional[str]:
    """If DJ Request Mode is active and caller is non-admin, queue an admin approval card and return req_id."""
    req_mode_on = await is_request_mode(original_chat_id)
    if not req_mode_on and vc_chat_id != original_chat_id:
        req_mode_on = await is_request_mode(vc_chat_id)
    if forceplay or not req_mode_on:
        return None
    if user_id in SUDOERS:
        return None
    admins = await _ensure_adminlist(original_chat_id)
    if user_id in admins:
        return None

    prune_pending_requests()
    req_id = uuid.uuid4().hex[:8]
    _PENDING_REQUESTS[req_id] = {
        "vc_chat_id": vc_chat_id,
        "original_chat_id": original_chat_id,
        "user_id": user_id,
        "user_name": user_name,
        "details": details,
        "streamtype": streamtype,
        "video": bool(video),
        "spotify": bool(spotify),
        "extra": extra,
        "created_at": time.time(),
    }

    if isinstance(details, dict):
        title = html.escape(str(details.get("title") or "Unknown")[:52])
        dur = html.escape(str(details.get("duration_min") or details.get("dur") or "0:00"))
    else:
        title = html.escape(str(details or "Stream URL")[:52])
        dur = "Live/URL"
    u_mention = f"<a href='tg://user?id={user_id}'>{html.escape(user_name or 'Member')}</a>"
    ded_txt = ""
    if isinstance(extra, dict) and extra.get("dedication"):
        ded_txt = f"\n• <b>ᴅᴇᴅɪᴄᴀᴛᴇᴅ :</b> {extra['dedication']}"

    buttons = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ ᴀᴘᴘʀᴏᴠᴇ", callback_data=f"djreq|ok|{req_id}"),
                InlineKeyboardButton("❌ ʀᴇᴊᴇᴄᴛ", callback_data=f"djreq|no|{req_id}"),
            ]
        ]
    )
    await app.send_message(
        original_chat_id,
        f"🎛️ <b>ᴅᴊ sᴏɴɢ ʀᴇǫᴜᴇsᴛ</b>\n\n"
        f"• <b>ᴛʀᴀᴄᴋ :</b> <code>{title}</code> (<code>{dur}</code>)\n"
        f"• <b>ʀᴇǫᴜᴇsᴛᴇᴅ ʙʏ :</b> {u_mention}"
        f"{ded_txt}\n\n"
        "<i>ᴀᴅᴍɪɴs ᴄᴀɴ ᴀᴘᴘʀᴏᴠᴇ ᴏʀ ᴅᴇᴄʟɪɴᴇ ᴛʜɪs ᴛʀᴀᴄᴋ ʙᴇʟᴏᴡ.</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=buttons,
    )
    return req_id


def _dj_nav_markup(_) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton(text=_["CLOSE_BUTTON"], callback_data="close"),
            ]
        ]
    )


@app.on_message(filters.command(["fairqueue", "cfairqueue"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminActual
async def cmd_fairqueue(cli, message: Message, _):
    """Toggle or set per-member upcoming track limit to prevent queue hogging."""
    cmd = (message.command[0] if message.command else "").lower()
    chat_id = (await get_cmode(message.chat.id)) if cmd.startswith("c") else message.chat.id
    if chat_id is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if not arg:
        cur = await get_fairqueue_limit(chat_id)
        st = f"ᴏɴ (ᴍᴀx {cur} sᴏɴɢs/ᴜsᴇʀ)" if cur > 0 else "ᴏғғ (ᴜɴʟɪᴍɪᴛᴇᴅ)"
        return await message.reply_text(
            f"🎚️ <b>ғᴀɪʀ ᴅᴊ ǫᴜᴇᴜᴇ ᴍᴏᴅᴇ :</b> <code>{st}</code>\n\n"
            "• <b>ᴜsᴀɢᴇ :</b> <code>/fairqueue on</code>, <code>/fairqueue off</code>, ᴏʀ <code>/fairqueue 2..10</code>\n"
            "<i>ɢʀᴏᴜᴘ ᴀᴅᴍɪɴs ᴀʀᴇ ᴀʟᴡᴀʏs ᴇxᴇᴍᴘᴛ.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=_dj_nav_markup(_),
        )

    if arg in ("off", "disable", "0", "no"):
        await set_fairqueue_limit(chat_id, 0)
        return await message.reply_text(
            "🎚️ <b>ғᴀɪʀ ᴅᴊ ǫᴜᴇᴜᴇ ᴍᴏᴅᴇ ᴅɪsᴀʙʟᴇᴅ.</b>",
            parse_mode=ParseMode.HTML,
            reply_markup=_dj_nav_markup(_),
        )

    if arg in ("on", "enable", "yes"):
        val = 3
    elif arg.isdigit():
        val = max(1, min(10, int(arg)))
    else:
        return await message.reply_text(
            "❌ <b>ɪɴᴠᴀʟɪᴅ ᴠᴀʟᴜᴇ.</b> ᴜsᴇ <code>on</code>, <code>off</code>, ᴏʀ ᴀ ɴᴜᴍʙᴇʀ (<code>1-10</code>).",
            parse_mode=ParseMode.HTML,
        )

    saved = await set_fairqueue_limit(chat_id, val)
    return await message.reply_text(
        f"✅ <b>ғᴀɪʀ ᴅᴊ ǫᴜᴇᴜᴇ ᴇɴᴀʙʟᴇᴅ :</b> ᴍᴀx <code>{saved}</code> ᴜᴘᴄᴏᴍɪɴɢ sᴏɴɢs ᴘᴇʀ ᴍᴇᴍʙᴇʀ.",
        parse_mode=ParseMode.HTML,
        reply_markup=_dj_nav_markup(_),
    )


@app.on_message(filters.command(["requestmode", "crequestmode", "djmode"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminActual
async def cmd_requestmode(cli, message: Message, _):
    """Toggle admin approval requirement for non-admin song requests."""
    cmd = (message.command[0] if message.command else "").lower()
    orig_cid = (await get_cmode(message.chat.id)) if cmd.startswith("c") else message.chat.id
    if orig_cid is None:
        return await message.reply_text(_["setting_7"], reply_markup=close_markup(_))
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if not arg:
        cur = await is_request_mode(orig_cid)
        st = "ᴇɴᴀʙʟᴇᴅ ✅" if cur else "ᴅɪsᴀʙʟᴇᴅ ❌"
        return await message.reply_text(
            f"🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ ᴀᴘᴘʀᴏᴠᴀʟ ᴍᴏᴅᴇ :</b> <code>{st}</code>\n\n"
            "• <b>ᴜsᴀɢᴇ :</b> <code>/requestmode on</code> | <code>/requestmode off</code>\n"
            "<i>ᴡʜᴇɴ ᴏɴ, ᴍᴇᴍʙᴇʀ sᴏɴɢ ʀᴇǫᴜᴇsᴛs ɴᴇᴇᴅ ᴀᴅᴍɪɴ ✅ ᴀᴘᴘʀᴏᴠᴀʟ ʙᴇғᴏʀᴇ ᴇɴᴛᴇʀɪɴɢ ᴠᴄ.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=_dj_nav_markup(_),
        )

    if arg in ("on", "enable", "yes", "1"):
        await set_request_mode(orig_cid, True)
        return await message.reply_text(
            "✅ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ ᴍᴏᴅᴇ ᴇɴᴀʙʟᴇᴅ!</b>\n<i>ᴍᴇᴍʙᴇʀ /play ʀᴇǫᴜᴇsᴛs ɴᴏᴡ ʀᴇǫᴜɪʀᴇ ᴀᴅᴍɪɴ ᴀᴘᴘʀᴏᴠᴀʟ.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=_dj_nav_markup(_),
        )
    if arg in ("off", "disable", "no", "0"):
        await set_request_mode(orig_cid, False)
        return await message.reply_text(
            "☑️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ ᴍᴏᴅᴇ ᴅɪsᴀʙʟᴇᴅ!</b>\n<i>ᴍᴇᴍʙᴇʀs ᴄᴀɴ ǫᴜᴇᴜᴇ ᴛʀᴀᴄᴋs ᴅɪʀᴇᴄᴛʟʏ ᴀɢᴀɪɴ.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=_dj_nav_markup(_),
        )
    return await message.reply_text("❌ ᴜsᴇ <code>/requestmode on</code> ᴏʀ <code>/requestmode off</code>.", parse_mode=ParseMode.HTML)


@app.on_callback_query(filters.regex(r"^djreq\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_dj_request(client, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    action, req_id = parts[1], parts[2]

    req = _PENDING_REQUESTS.get(req_id)
    if not req:
        return await callback.answer("⏰ This DJ request has expired or was handled.", show_alert=True)

    uid = callback.from_user.id
    chat_id = callback.message.chat.id
    if int(req.get("original_chat_id") or 0) != chat_id:
        return await callback.answer("Unauthorized chat.", show_alert=True)

    is_admin = (uid in SUDOERS) or (uid in await _ensure_adminlist(chat_id))
    if action == "no":
        if not is_admin and uid != int(req.get("user_id") or 0):
            return await callback.answer("Only admins or the requester can cancel this.", show_alert=True)
        _PENDING_REQUESTS.pop(req_id, None)
        await callback.answer("Request declined.")
        with contextlib.suppress(Exception):
            await callback.edit_message_text(
                f"❌ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ ᴅᴇᴄʟɪɴᴇᴅ</b> ʙʏ {callback.from_user.mention}.",
                parse_mode=ParseMode.HTML,
            )
        return

    if action != "ok" or not is_admin:
        return await callback.answer("Only group admins can approve requests.", show_alert=True)

    _PENDING_REQUESTS.pop(req_id, None)
    await callback.answer("✅ Approved! Queueing track...")
    lang = await get_lang(chat_id)
    _ = get_string(lang)
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            f"⏳ <b>ᴀᴘᴘʀᴏᴠᴇᴅ ʙʏ {callback.from_user.mention}</b> — sᴛᴀʀᴛɪɴɢ ᴘʟᴀʏʙᴀᴄᴋ...",
            parse_mode=ParseMode.HTML,
        )
    try:
        ok_ass, err_ass = await ensure_assistant_in_chat(req["vc_chat_id"])
        if not ok_ass:
            raise RuntimeError(err_ass or "Assistant unavailable for voice chat.")
        details = req["details"]
        was_active = await is_active_chat(req["vc_chat_id"])
        await stream(
            _,
            callback.message,
            req["user_id"],
            details,
            req["vc_chat_id"],
            req["user_name"],
            chat_id,
            video=req["video"],
            streamtype=req["streamtype"],
            spotify=req["spotify"],
            extra=req.get("extra"),
        )
        if not (req["streamtype"] == "index" and was_active):
            with contextlib.suppress(Exception):
                await callback.message.delete()
    except Exception as exc:
        from AnnieXMedia.core.security import redact_secrets

        with contextlib.suppress(Exception):
            await callback.edit_message_text(
                f"⚠️ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ǫᴜᴇᴜᴇ :</b> <code>{html.escape(redact_secrets(str(exc))[:180])}</code>",
                parse_mode=ParseMode.HTML,
            )
