# Authored By Certified Coders © 2025
import contextlib
import html
import random
from pyrogram import filters
from pyrogram.enums import ParseMode

from AnnieXMedia import YouTube, app
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.plugins.admins.djmode import maybe_submit_dj_request
from AnnieXMedia.utils.channelplay import get_channeplayCB
from AnnieXMedia.utils.decorators.language import languageCB
from AnnieXMedia.utils.errors import capture_callback_err
from AnnieXMedia.utils.stream.stream import stream
from config import AYU, BANNED_USERS, lyrical


@app.on_callback_query(filters.regex(r"^LiveStream\s") & ~BANNED_USERS)
@capture_callback_err
@languageCB
async def play_live_stream(client, CallbackQuery, _):
    if not CallbackQuery.data or not CallbackQuery.message:
        return
    parts = CallbackQuery.data.strip().split(None, 1)
    if len(parts) < 2 or parts[1].count("|") != 4:
        return
    vidid, user_id, mode, cplay, fplay = parts[1].split("|")
    if not user_id.isdigit():
        return

    if not CallbackQuery.from_user or CallbackQuery.from_user.id != int(user_id):
        try:
            return await CallbackQuery.answer(_["playcb_1"], show_alert=True)
        except Exception:
            return

    try:
        chat_id, channel = await get_channeplayCB(_, cplay, CallbackQuery)
    except Exception:
        return
    if not chat_id:
        return

    is_video = mode == "v"
    forceplay = fplay == "f"
    user_name = CallbackQuery.from_user.first_name if CallbackQuery.from_user else "User"

    orig_chat_id = CallbackQuery.message.chat.id
    try:
        await CallbackQuery.message.delete()
    except Exception:
        pass
    try:
        await CallbackQuery.answer()
    except Exception:
        pass

    safe_chan = html.escape(str(channel)) if channel else ""
    mystic = await app.send_message(
        orig_chat_id,
        _["play_2"].format(safe_chan) if safe_chan else random.choice(AYU),
        parse_mode=ParseMode.HTML,
    )

    vidid = lyrical.get(vidid, vidid)
    try:
        details, _track_id = await YouTube.track("", videoid=vidid)
    except Exception as e:
        with contextlib.suppress(Exception):
            await mystic.edit_text(
                f"{_['play_3']}\nʀᴇᴀsᴏɴ: {html.escape(redact_secrets(str(e))[:300])}",
                parse_mode=ParseMode.HTML,
            )
        return

    if not details.get("duration_min"):
        try:
            if not forceplay:
                req_id = await maybe_submit_dj_request(
                    vc_chat_id=chat_id,
                    original_chat_id=orig_chat_id,
                    user_id=int(user_id),
                    user_name=user_name,
                    details=details,
                    streamtype="live",
                    video=bool(is_video),
                )
                if req_id:
                    with contextlib.suppress(Exception):
                        await mystic.edit_text(
                            "🎛️ <b>ᴅᴊ ʀᴇǫᴜᴇsᴛ sᴜʙᴍɪᴛᴛᴇᴅ!</b>\n<i>ᴡᴀɪᴛɪɴɢ ғᴏʀ ᴀɴ ᴀᴅᴍɪɴ ᴛᴏ ✅ ᴀᴘᴘʀᴏᴠᴇ ɪɴ ᴄʜᴀᴛ.</i>",
                            parse_mode=ParseMode.HTML,
                        )
                    return
            await stream(
                _,
                mystic,
                int(user_id),
                details,
                chat_id,
                user_name,
                orig_chat_id,
                is_video,
                streamtype="live",
                forceplay=forceplay,
            )
        except Exception as e:
            ex_type = type(e).__name__
            err = redact_secrets(str(e)) if ex_type == "AssistantErr" else _["general_2"].format(ex_type)
            with contextlib.suppress(Exception):
                await mystic.edit_text(err, parse_mode=ParseMode.HTML)
            return
    else:
        with contextlib.suppress(Exception):
            await mystic.edit_text("» ɴᴏᴛ ᴀ ʟɪᴠᴇ sᴛʀᴇᴀᴍ.")
        return

    try:
        await mystic.delete()
    except Exception:
        pass
