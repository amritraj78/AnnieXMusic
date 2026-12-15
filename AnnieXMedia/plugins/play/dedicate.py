# Authored By Certified Coders © 2025
"""Song Dedication Command (/dedicate @user <song> [| <note>])."""
import contextlib
import html
import re

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import YouTube, app
from AnnieXMedia.plugins.admins.djmode import maybe_submit_dj_request
from AnnieXMedia.utils.decorators.play import PlayWrapper
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import time_to_seconds
from AnnieXMedia.utils.stream.stream import stream
import config
from config import BANNED_USERS


def _parse_dedication(message: Message) -> tuple[str, str]:
    """Extract (recipient_html, song_query_and_note) cleanly from reply or @mention."""
    raw_args = (message.text or "").split(None, 1)
    body = raw_args[1].strip() if len(raw_args) > 1 else ""
    body = re.sub(r"(?:^|\s)-v(?:\s|$)", " ", body).strip()
    recipient_html = ""

    if (
        message.reply_to_message
        and not getattr(message.reply_to_message, "forum_topic_created", None)
        and message.reply_to_message.from_user
    ):
        u = message.reply_to_message.from_user
        disp_name = html.escape((u.first_name or "Someone Special")[:24])
        recipient_html = f'<a href="tg://user?id={u.id}">{disp_name}</a>'
        # Strip leading @mention if also typed while replying
        body = re.sub(r"^@\w+\s+", "", body).strip()
    else:
        m = re.match(r"^(@\w+)\s+(.+)$", body)
        if m:
            recipient_html = html.escape(m.group(1)[:36])
            body = m.group(2).strip()

    if not recipient_html:
        recipient_html = "Everyone ✨"

    if "|" in body:
        song_part, note_part = body.split("|", 1)
        song_q = song_part.strip()
        note = html.escape(note_part.strip()[:45])
        ded_txt = f"{recipient_html} — <i>“{note}”</i>" if note else recipient_html
    else:
        song_q = body.strip()
        ded_txt = recipient_html
    return ded_txt, song_q


@app.on_message(
    filters.command(["dedicate", "vdedicate", "cdedicate"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@PlayWrapper
async def cmd_dedicate(
    client,
    message: Message,
    _,
    chat_id,
    video,
    channel,
    playmode,
    url,
    fplay,
):
    """Dedicate a song to a group member with an optional heartfelt note."""
    dedication_html, query = _parse_dedication(message)
    if not query or len(query) < 2:
        return await message.reply_text(
            "💝 <b>ᴜsᴀɢᴇ :</b>\n"
            "• <code>/dedicate @username Tum Hi Ho | Happy Birthday!</code>\n"
            "• ᴏʀ ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴍᴇssᴀɢᴇ: <code>/dedicate Kesariya | For you</code>",
            parse_mode=ParseMode.HTML,
        )

    mystic = await message.reply_text("💝 <b>ᴘʀᴇᴘᴀʀɪɴɢ ʏᴏᴜʀ sᴏɴɢ ᴅᴇᴅɪᴄᴀᴛɪᴏɴ...</b>", parse_mode=ParseMode.HTML)
    try:
        details, _vid = await YouTube.track(query)
    except Exception:
        return await mystic.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ғɪɴᴅ ᴛʜᴀᴛ sᴏɴɢ.</b>", parse_mode=ParseMode.HTML)

    if not details.get("duration_min"):
        return await mystic.edit_text("⚠️ <b>ʟɪᴠᴇ sᴛʀᴇᴀᴍs ᴄᴀɴɴᴏᴛ ʙᴇ ᴅᴇᴅɪᴄᴀᴛᴇᴅ.</b>", parse_mode=ParseMode.HTML)
    dur_sec = time_to_seconds(details["duration_min"])
    if dur_sec and dur_sec > config.DURATION_LIMIT:
        return await mystic.edit_text(
            _["play_6"].format(config.DURATION_LIMIT_MIN, app.mention),
            parse_mode=ParseMode.HTML,
        )

    uid = message.from_user.id if message.from_user else message.chat.id
    uname = (message.from_user.first_name if message.from_user else None) or "Member"

    req_id = await maybe_submit_dj_request(
        vc_chat_id=chat_id,
        original_chat_id=message.chat.id,
        user_id=uid,
        user_name=uname,
        details=details,
        streamtype="youtube",
        video=bool(video),
        extra={"dedication": dedication_html},
    )
    if req_id:
        return await mystic.edit_text(
            "🎛️ <b>ᴅᴇᴅɪᴄᴀᴛɪᴏɴ sᴜʙᴍɪᴛᴛᴇᴅ ғᴏʀ ᴅᴊ ᴀᴅᴍɪɴ ᴀᴘᴘʀᴏᴠᴀʟ!</b>",
            parse_mode=ParseMode.HTML,
        )

    try:
        await stream(
            _,
            mystic,
            uid,
            details,
            chat_id,
            uname,
            message.chat.id,
            video=bool(video),
            streamtype="youtube",
            forceplay=bool(fplay),
            extra={"dedication": dedication_html},
        )
    except Exception as exc:
        err = str(exc) if type(exc).__name__ == "AssistantErr" else _["general_2"].format(type(exc).__name__)
        return await mystic.edit_text(err, parse_mode=ParseMode.HTML)

    with contextlib.suppress(Exception):
        await mystic.delete()
