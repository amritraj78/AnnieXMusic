# Authored By Certified Coders © 2025
"""Secret Anonymous Song Confessions (/confess) from group or private DM."""
import contextlib
import html
import re
import time
from typing import Dict, Tuple

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
from pyrogram.types import Message

import config
from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.core.party_sync import is_track_blocked_for_chat
from AnnieXMedia.plugins.admins.djmode import maybe_submit_dj_request
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import get_cmode, get_lang, get_playtype, is_maintenance
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.stream.stream import stream
from config import BANNED_USERS
from strings import get_string

_CONFESS_COOLDOWN: Dict[int, float] = {}
_COOLDOWN_SEC = 45.0


def _parse_confess_body(body: str) -> Tuple[str, str, str]:
    """Return (target_hint_html, song_query, secret_note_html)."""
    clean = body.strip()
    target_html = ""
    m = re.match(r"^(@\w+)\s+(.+)$", clean)
    if m:
        target_html = html.escape(m.group(1))
        clean = m.group(2).strip()

    if "|" in clean:
        song_part, note_part = clean.split("|", 1)
        song_q = song_part.strip()
        note_clean = html.escape(note_part.strip()[:120])
    else:
        song_q = clean.strip()
        note_clean = ""
    return target_html, song_q, note_clean


@app.on_message(filters.command(["confess", "secretplay", "crushsong"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_confess(_, message: Message):
    """Stream an anonymous song dedication in VC and auto-delete the sender's message."""
    if not message.from_user:
        return
    uid = message.from_user.id

    if await is_maintenance() is False and uid not in SUDOERS:
        return await message.reply_text(
            f"{app.mention} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ.",
            parse_mode=ParseMode.HTML,
        )

    is_pm = message.chat.type == ChatType.PRIVATE
    raw_parts = (message.text or "").split(None, 1)
    body = raw_parts[1].strip() if len(raw_parts) > 1 else ""

    if is_pm:
        # In private DM: /confess <group_chat_id> [@target] <song> | <secret note>
        tokens = body.split(None, 1)
        if len(tokens) < 2 or not tokens[0].lstrip("-").isdigit():
            return await message.reply_text(
                "💌 <b>ᴀɴᴏɴʏᴍᴏᴜs sᴏɴɢ ᴄᴏɴғᴇssɪᴏɴ (ᴘᴍ ᴍᴏᴅᴇ)</b>\n\n"
                "• <b>ᴜsᴀɢᴇ :</b> <code>/confess &lt;group_id&gt; [@crush] &lt;song&gt; | &lt;secret note&gt;</code>\n"
                "• <b>ᴇxᴀᴍᴘʟᴇ :</b> <code>/confess -1001234567890 Tum Hi Ho | You always brighten the VC!</code>",
                parse_mode=ParseMode.HTML,
            )
        target_group_id = int(tokens[0])
        if target_group_id >= 0:
            return await message.reply_text(
                "❌ <b>ɢʀᴏᴜᴘ ɪᴅ ᴍᴜsᴛ ʙᴇ ᴀ ɢʀᴏᴜᴘ/sᴜᴘᴇʀɢʀᴏᴜᴘ ɪᴅ</b> (e.g. <code>-1001234567890</code>).",
                parse_mode=ParseMode.HTML,
            )
        body = tokens[1].strip()
        try:
            member = await app.get_chat_member(target_group_id, uid)
            if member.status not in (
                ChatMemberStatus.OWNER,
                ChatMemberStatus.ADMINISTRATOR,
                ChatMemberStatus.MEMBER,
                ChatMemberStatus.RESTRICTED,
            ) or not getattr(member, "is_member", True):
                return await message.reply_text("❌ <b>ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ᴀ ᴍᴇᴍʙᴇʀ ᴏғ ᴛʜᴀᴛ ɢʀᴏᴜᴘ ᴛᴏ sᴇɴᴅ ᴀ ᴄᴏɴғᴇssɪᴏɴ.</b>", parse_mode=ParseMode.HTML)
        except Exception:
            return await message.reply_text("❌ <b>ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ᴀ ᴍᴇᴍʙᴇʀ ᴏғ ᴛʜᴀᴛ ɢʀᴏᴜᴘ ᴛᴏ sᴇɴᴅ ᴀ ᴄᴏɴғᴇssɪᴏɴ.</b>", parse_mode=ParseMode.HTML)
    else:
        target_group_id = message.chat.id
        # Delete caller message immediately so confession stays anonymous!
        with contextlib.suppress(Exception):
            await message.delete()

    _ = get_string(await get_lang(target_group_id))
    target_html, song_q, note_html = _parse_confess_body(body)
    if not song_q or len(song_q) < 2:
        usage = (
            "💌 <b>sᴇᴄʀᴇᴛ sᴏɴɢ ᴄᴏɴғᴇssɪᴏɴ</b>\n\n"
            "• <code>/confess Tum Hi Ho | Someone secretly misses you</code>\n"
            "• <code>/confess @user Kesariya | Smile today!</code>\n"
            "• <i>ᴛɪᴘ: ᴅᴍ me </i><code>/confess &lt;group_id&gt; ...</code><i> ғᴏʀ 100% ɪɴᴠɪsɪʙʟᴇ sᴇɴᴅɪɴɢ!</i>"
        )
        return await app.send_message(message.chat.id, usage, parse_mode=ParseMode.HTML, reply_markup=close_markup(_))

    if uid not in SUDOERS:
        if await get_playtype(target_group_id) != "Everyone":
            if uid not in await _ensure_adminlist(target_group_id):
                return await app.send_message(message.chat.id, _["play_4"])

        now = time.monotonic()
        last = _CONFESS_COOLDOWN.get(uid, 0.0)
        if (now - last) < _COOLDOWN_SEC:
            rem = int(_COOLDOWN_SEC - (now - last)) + 1
            note_wait = f"⏳ ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ <code>{rem}s</code> ʙᴇғᴏʀᴇ sᴇɴᴅɪɴɢ ᴀɴᴏᴛʜᴇʀ sᴇᴄʀᴇᴛ ᴄᴏɴғᴇssɪᴏɴ."
            return await app.send_message(message.chat.id, note_wait, parse_mode=ParseMode.HTML)
        if len(_CONFESS_COOLDOWN) > 2048:
            _CONFESS_COOLDOWN.clear()
        _CONFESS_COOLDOWN[uid] = now

    reply_target = message.chat.id
    status = await app.send_message(
        reply_target,
        "🎭 <b>ᴘʀᴇᴘᴀʀɪɴɢ sᴇᴄʀᴇᴛ ᴍᴜsɪᴄ ᴄᴏɴғᴇssɪᴏɴ...</b>",
        parse_mode=ParseMode.HTML,
    )
    try:
        details, _vid = await YouTube.track(song_q)
    except Exception:
        return await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғɪɴᴅ ᴛʜᴀᴛ sᴏɴɢ.</b>", parse_mode=ParseMode.HTML)

    if not details.get("duration_min"):
        return await status.edit_text("⚠️ <b>ʟɪᴠᴇ sᴛʀᴇᴀᴍs ᴄᴀɴɴᴏᴛ ʙᴇ ᴄᴏɴғᴇssᴇᴅ.</b>", parse_mode=ParseMode.HTML)
    dur_sec = time_to_seconds(details["duration_min"])
    if dur_sec and dur_sec > config.DURATION_LIMIT:
        return await status.edit_text(_["play_6"].format(config.DURATION_LIMIT_MIN, app.mention), parse_mode=ParseMode.HTML)

    blocked = await is_track_blocked_for_chat(target_group_id, str(details.get("title") or ""), dur_sec)
    if blocked:
        return await status.edit_text(f"🚫 <b>ʙʟᴏᴄᴋᴇᴅ :</b> <code>{html.escape(blocked)}</code>", parse_mode=ParseMode.HTML)

    vc_cid = (await get_cmode(target_group_id)) or target_group_id
    ok_ass, err_ass = await ensure_assistant_in_chat(vc_cid)
    if not ok_ass:
        return await status.edit_text(f"❌ <code>{html.escape(err_ass or 'Assistant unavailable')}</code>", parse_mode=ParseMode.HTML)

    header = f"🎭 Secret Admirer → {target_html}" if target_html else "🎭 Secret Admirer"
    dedication_html = f"{header} — <i>“{note_html}”</i>" if note_html else header

    req_id = await maybe_submit_dj_request(
        vc_chat_id=vc_cid,
        original_chat_id=target_group_id,
        user_id=uid,
        user_name="🎭 Secret Admirer",
        details=details,
        streamtype="youtube",
        extra={"dedication": dedication_html},
    )
    if req_id:
        return await status.edit_text(
            "🎛️ <b>ᴀɴᴏɴʏᴍᴏᴜs ᴄᴏɴғᴇssɪᴏɴ sᴜʙᴍɪᴛᴛᴇᴅ ᴛᴏ ᴅᴊ ᴀᴅᴍɪɴs!</b>",
            parse_mode=ParseMode.HTML,
        )

    try:
        await stream(
            _,
            status,
            uid,
            details,
            vc_cid,
            "🎭 Secret Admirer",
            target_group_id,
            video=False,
            streamtype="youtube",
            extra={"dedication": dedication_html},
        )
    except Exception as exc:
        err = str(exc) if type(exc).__name__ == "AssistantErr" else _["general_2"].format(type(exc).__name__)
        return await status.edit_text(err, parse_mode=ParseMode.HTML)

    with contextlib.suppress(Exception):
        await status.delete()

    confess_card = (
        f"💌 <b>ᴀɴᴏɴʏᴍᴏᴜs sᴏɴɢ ᴄᴏɴғᴇssɪᴏɴ</b>\n\n"
        f"• <b>ᴛʀᴀᴄᴋ :</b> <code>{html.escape(str(details.get('title') or '')[:54])}</code>\n"
        + (f"• <b>ғᴏʀ :</b> {target_html}\n" if target_html else "")
        + (f"• <b>ɴᴏᴛᴇ :</b> <i>“{note_html}”</i>\n" if note_html else "")
        + "\n<i>✨ sᴇɴᴛ sᴇᴄʀᴇᴛʟʏ ᴠɪᴀ /confess</i>"
    )
    with contextlib.suppress(Exception):
        await app.send_message(
            target_group_id,
            confess_card,
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_),
        )
    if is_pm:
        with contextlib.suppress(Exception):
            await app.send_message(
                uid,
                "✅ <b>ʏᴏᴜʀ ᴀɴᴏɴʏᴍᴏᴜs ᴄᴏɴғᴇssɪᴏɴ ʜᴀs ʙᴇᴇɴ ᴅᴇʟɪᴠᴇʀᴇᴅ ᴛᴏ ᴛʜᴇ ɢʀᴏᴜᴘ ᴠᴄ!</b>",
                parse_mode=ParseMode.HTML,
            )
