# Authored By Certified Coders © 2025
"""Priority Queue Control Commands: /playnext, /remove, /move, /jump."""
import contextlib
import html
import re
import time
from typing import Optional, Tuple

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Message

import config
from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.core.call import StreamController, resolve_track_source, send_now_playing_card
from AnnieXMedia.core.party_sync import is_track_blocked_for_chat
from AnnieXMedia.core.prefetch import record_played_track, schedule_prefetch_next
from AnnieXMedia.core.vc_state import schedule_snapshot_save
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import (
    get_cmode,
    is_active_chat,
    is_maintenance,
    is_nonadmin_chat,
    music_on,
    set_loop,
)
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.logger import play_logs
from AnnieXMedia.utils.stream.autoclear import auto_clean
from AnnieXMedia.utils.stream.stream import stream
from config import BANNED_USERS


async def _resolve_queue_admin_target(
    message: Message,
    _,
    *,
    require_active: bool = True,
) -> Tuple[Optional[int], Optional[str]]:
    """Validate permissions + cplay target for queue management commands."""
    if await is_maintenance() is False:
        if not message.from_user or message.from_user.id not in SUDOERS:
            return None, (
                f"{app.mention} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ, ᴠɪsɪᴛ "
                f"<a href={html.escape(config.SUPPORT_CHAT)}>sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a>."
            )
    if message.sender_chat:
        upl = InlineKeyboardMarkup(
            [[InlineKeyboardButton(text="ʜᴏᴡ ᴛᴏ ғɪx ?", callback_data="AnonymousAdmin")]]
        )
        await message.reply_text(_["general_3"], reply_markup=upl)
        return None, None

    cmd = (message.command[0] if message.command else "").lower()
    is_c = cmd.startswith("c")
    if is_c:
        vc_cid = await get_cmode(message.chat.id)
        if vc_cid is None:
            return None, _["setting_7"]
        try:
            await app.get_chat(vc_cid)
        except Exception:
            return None, _["cplay_4"]
    else:
        vc_cid = message.chat.id

    uid = message.from_user.id if message.from_user else 0
    if not await is_nonadmin_chat(message.chat.id) and uid not in SUDOERS:
        admins = await _ensure_adminlist(message.chat.id)
        if not admins:
            return None, _["admin_13"]
        if uid not in admins:
            return None, _["admin_14"]

    if require_active and not await is_active_chat(vc_cid):
        return None, _["general_5"]
    return vc_cid, None


@app.on_message(
    filters.command(["playnext", "vplaynext", "cplaynext", "cvplaynext"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@language
async def cmd_playnext(_, message: Message, _lang):
    """Queue a track at #1 (Up Next) ahead of the existing waiting queue."""
    vc_cid, err_msg = await _resolve_queue_admin_target(message, _lang, require_active=False)
    if err_msg:
        return await message.reply_text(err_msg, parse_mode=ParseMode.HTML)
    if vc_cid is None:
        return

    raw_parts = (message.text or message.caption or "").split(None, 1)
    query = raw_parts[1].strip() if len(raw_parts) > 1 else ""
    cmd_name = (message.command[0] if message.command else "").lower()
    is_video = "v" in cmd_name.replace("c", "", 1) or bool(re.search(r"(?:^|\s)-v(?:\s|$)", query))
    query = re.sub(r"(?:^|\s)-v(?:\s|$)", " ", query).strip()
    if len(query) < 2:
        return await message.reply_text(
            "⚡ <b>ᴜsᴀɢᴇ :</b> <code>/playnext &lt;song name or youtube link&gt;</code>\n"
            "<i>ɪɴsᴇʀᴛs ᴛʜᴇ ᴛʀᴀᴄᴋ ᴀᴛ #1 (ᴜᴘ ɴᴇxᴛ) ɪɴ ʏᴏᴜʀ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ǫᴜᴇᴜᴇ.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )

    mystic = await message.reply_text("⚡ <b>ᴘʀᴇᴘᴀʀɪɴɢ ᴘʀɪᴏʀɪᴛʏ ᴛʀᴀᴄᴋ...</b>", parse_mode=ParseMode.HTML)
    try:
        details, _vid = await YouTube.track(query)
    except Exception:
        return await mystic.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғɪɴᴅ ᴛʜᴀᴛ sᴏɴɢ.</b>", parse_mode=ParseMode.HTML)

    if not details.get("duration_min"):
        return await mystic.edit_text("⚠️ <b>ʟɪᴠᴇ sᴛʀᴇᴀᴍs ᴄᴀɴɴᴏᴛ ʙᴇ ǫᴜᴇᴜᴇᴅ ɴᴇxᴛ.</b>", parse_mode=ParseMode.HTML)
    dur_sec = time_to_seconds(details["duration_min"])
    if dur_sec and dur_sec > config.DURATION_LIMIT:
        return await mystic.edit_text(
            _lang["play_6"].format(config.DURATION_LIMIT_MIN, app.mention),
            parse_mode=ParseMode.HTML,
        )

    blocked_reason = await is_track_blocked_for_chat(
        message.chat.id, str(details.get("title") or ""), dur_sec
    )
    if blocked_reason:
        return await mystic.edit_text(f"🚫 <b>ʙʟᴏᴄᴋᴇᴅ :</b> <code>{html.escape(blocked_reason)}</code>", parse_mode=ParseMode.HTML)

    ok_ass, err_ass = await ensure_assistant_in_chat(vc_cid)
    if not ok_ass:
        return await mystic.edit_text(
            f"❌ <code>{html.escape(err_ass or 'Assistant unavailable')}</code>",
            parse_mode=ParseMode.HTML,
        )

    uid = message.from_user.id if message.from_user else message.chat.id
    uname = (message.from_user.first_name if message.from_user else None) or "Admin"
    try:
        await stream(
            _lang,
            mystic,
            uid,
            details,
            vc_cid,
            uname,
            message.chat.id,
            video=bool(is_video),
            streamtype="youtube",
            extra={"insert_next": True},
        )
    except Exception as exc:
        err = str(exc) if type(exc).__name__ == "AssistantErr" else _lang["general_2"].format(type(exc).__name__)
        return await mystic.edit_text(err, parse_mode=ParseMode.HTML)

    with contextlib.suppress(Exception):
        await mystic.delete()
    await play_logs(message, streamtype="PlayNext [Youtube]")


@app.on_message(filters.command(["remove", "cremove", "qdel"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_remove_queue(_, message: Message, _lang):
    """Remove an upcoming track by 1-based queue number (`/remove 2` or `/remove last`)."""
    vc_cid, err_msg = await _resolve_queue_admin_target(message, _lang, require_active=True)
    if err_msg:
        return await message.reply_text(err_msg, parse_mode=ParseMode.HTML)
    if vc_cid is None:
        return

    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    removed = None
    err_reply = None
    idx = 0
    async with StreamController._lock_for(vc_cid):
        q_list = db.get(vc_cid) or []
        if len(q_list) <= 1:
            err_reply = "📭 <b>ɴᴏ ᴜᴘᴄᴏᴍɪɴɢ ᴛʀᴀᴄᴋs ᴛᴏ ʀᴇᴍᴏᴠᴇ.</b>"
        else:
            if arg == "last":
                idx = len(q_list) - 1
            elif arg.isascii() and arg.isdigit():
                idx = int(arg)
            else:
                err_reply = f"🗑️ <b>ᴜsᴀɢᴇ :</b> <code>/remove &lt;1-{len(q_list) - 1} | last&gt;</code>"
            if err_reply is None:
                if not (1 <= idx < len(q_list)):
                    err_reply = f"❌ <b>ɪɴᴠᴀʟɪᴅ ᴘᴏsɪᴛɪᴏɴ.</b> ᴠᴀʟɪᴅ ʀᴀɴɢᴇ: <code>1-{len(q_list) - 1}</code>."
                else:
                    removed = q_list.pop(idx)
    if err_reply:
        return await message.reply_text(err_reply, parse_mode=ParseMode.HTML)

    if removed:
        await auto_clean(removed)
    schedule_snapshot_save(vc_cid, force=True)
    schedule_prefetch_next(vc_cid)
    title = html.escape(str((removed or {}).get("title") or "Track")[:48])
    who = message.from_user.mention if message.from_user else "Admin"
    await message.reply_text(
        f"🗑️ <b>ʀᴇᴍᴏᴠᴇᴅ #{idx} :</b> <code>{title}</code>\n• <b>ʙʏ :</b> {who}",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )


@app.on_message(filters.command(["move", "cmove"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_move_queue(_, message: Message, _lang):
    """Move a queued song from one position to another (`/move 4 1`)."""
    vc_cid, err_msg = await _resolve_queue_admin_target(message, _lang, require_active=True)
    if err_msg:
        return await message.reply_text(err_msg, parse_mode=ParseMode.HTML)
    if vc_cid is None:
        return

    args = message.command[1:] if len(message.command or []) > 2 else []
    if len(args) < 2 or not (args[0].isascii() and args[0].isdigit() and args[1].isascii() and args[1].isdigit()):
        return await message.reply_text(
            "🔀 <b>ᴜsᴀɢᴇ :</b> <code>/move &lt;from&gt; &lt;to&gt;</code> (ᴇ.ɢ. <code>/move 4 1</code>)",
            parse_mode=ParseMode.HTML,
        )
    src_i, dst_i = int(args[0]), int(args[1])

    err_reply = None
    item = None
    async with StreamController._lock_for(vc_cid):
        q_list = db.get(vc_cid) or []
        max_idx = len(q_list) - 1
        if max_idx < 2:
            err_reply = "ℹ️ <b>ɴᴇᴇᴅ ᴀᴛ ʟᴇᴀsᴛ 2 ᴜᴘᴄᴏᴍɪɴɢ ᴛʀᴀᴄᴋs ᴛᴏ ʀᴇᴏʀᴅᴇʀ.</b>"
        elif not (1 <= src_i <= max_idx and 1 <= dst_i <= max_idx):
            err_reply = f"❌ <b>ᴘᴏsɪᴛɪᴏɴs ᴍᴜsᴛ ʙᴇ ʙᴇᴛᴡᴇᴇɴ <code>1</code> ᴀɴᴅ <code>{max_idx}</code>.</b>"
        elif src_i == dst_i:
            err_reply = "ℹ️ <b>ᴛʀᴀᴄᴋ ɪs ᴀʟʀᴇᴀᴅʏ ᴀᴛ ᴛʜᴀᴛ ᴘᴏsɪᴛɪᴏɴ.</b>"
        else:
            item = q_list.pop(src_i)
            q_list.insert(dst_i, item)
    if err_reply:
        return await message.reply_text(err_reply, parse_mode=ParseMode.HTML)

    schedule_snapshot_save(vc_cid, force=True)
    schedule_prefetch_next(vc_cid)
    title = html.escape(str(item.get("title") or "Track")[:48])
    await message.reply_text(
        f"⏫ <b>ᴍᴏᴠᴇᴅ</b> <code>{title}</code> <b>ғʀᴏᴍ #{src_i} → #{dst_i}</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )


@app.on_message(filters.command(["jump", "cjump"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_jump_queue(_, message: Message, _lang):
    """Jump immediately to queued track #N without discarding other waiting songs."""
    vc_cid, err_msg = await _resolve_queue_admin_target(message, _lang, require_active=True)
    if err_msg:
        return await message.reply_text(err_msg, parse_mode=ParseMode.HTML)
    if vc_cid is None:
        return

    arg = message.command[1].strip() if len(message.command or []) > 1 else ""
    if not (arg.isascii() and arg.isdigit()):
        return await message.reply_text(
            "⏭️ <b>ᴜsᴀɢᴇ :</b> <code>/jump &lt;queue number&gt;</code> (ᴊᴜᴍᴘs sᴛʀᴀɪɢʜᴛ ᴛᴏ ᴛʜᴀᴛ ᴛʀᴀᴄᴋ)",
            parse_mode=ParseMode.HTML,
        )
    target_idx = int(arg)

    popped = None
    err_reply = None
    async with StreamController._lock_for(vc_cid):
        StreamController._mark_transition(vc_cid)
        q_list = db.get(vc_cid) or []
        if len(q_list) <= 1:
            err_reply = _lang["admin_10"]
        elif not (1 <= target_idx < len(q_list)):
            err_reply = _lang["admin_11"].format(len(q_list) - 1)
        else:
            chosen = q_list.pop(target_idx)
            popped = q_list.pop(0)
            q_list.insert(0, chosen)
    if err_reply:
        return await message.reply_text(err_reply)

    if popped:
        await auto_clean(popped)
    await set_loop(vc_cid, 0)

    next_track = (db.get(vc_cid) or [None])[0]
    if not isinstance(next_track, dict):
        return
    queued = str(next_track.get("file") or "")
    status = str(next_track.get("streamtype") or "") == "video"
    mystic = None
    if "vid_" in queued:
        mystic = await message.reply_text(_lang["call_7"], link_preview_options=LinkPreviewOptions(is_disabled=True))

    src, direct, _is_live = await resolve_track_source(
        next_track, is_video=status, mystic=mystic, prefer_download=True
    )
    if not src:
        if mystic:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_lang["call_6"])
        else:
            await message.reply_text(_lang["call_6"])
        from AnnieXMedia.utils.database import group_assistant

        with contextlib.suppress(Exception):
            await StreamController._abort_failed_track(await group_assistant(StreamController, vc_cid), vc_cid, pop_front=True)
        return

    try:
        await StreamController.skip_stream(vc_cid, src, video=status, image=None)
    except Exception:
        if mystic:
            with contextlib.suppress(Exception):
                await mystic.edit_text(_lang["call_6"])
        else:
            await message.reply_text(_lang["call_6"])
        from AnnieXMedia.utils.database import group_assistant

        with contextlib.suppress(Exception):
            await StreamController._abort_failed_track(await group_assistant(StreamController, vc_cid), vc_cid, pop_front=True)
        return

    await music_on(vc_cid)
    cur_list = db.get(vc_cid)
    if cur_list and isinstance(cur_list[0], dict):
        if direct and "vid_" in queued:
            cur_list[0]["file"] = src
        cur_list[0]["played"] = 0
        cur_list[0]["played_started_at"] = time.time()
        cur_list[0]["_vc_chat_id"] = vc_cid
        record_played_track(vc_cid, cur_list[0])
        schedule_snapshot_save(vc_cid, force=True)
    if mystic:
        with contextlib.suppress(Exception):
            await mystic.delete()

    if cur_list:
        await send_now_playing_card(message.chat.id, cur_list[0], _lang, reply_msg=message)
    schedule_prefetch_next(vc_cid)
