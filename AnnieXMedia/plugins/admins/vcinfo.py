# Authored By Certified Coders © 2025
import contextlib
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from config import BANNED_USERS
from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.utils.database import group_assistant
from AnnieXMedia.utils.admin_filters import admin_filter
from AnnieXMedia.utils.errors import capture_err


@app.on_message(filters.command(["vcinfo", "vcmembers"]) & filters.group & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def vc_info(client, message: Message):
    chat_id = message.chat.id
    try:
        assistant = await group_assistant(StreamController, chat_id)
        if assistant is None:
            return await message.reply_text("❌ No assistant is connected to this chat.")
        participants = (await assistant.get_participants(chat_id)) or []

        if not participants:
            return await message.reply_text("❌ No users found in the voice chat.")

        uids = [p.user_id for p in participants if getattr(p, "user_id", None)][:90]
        users_map = {}
        for i in range(0, len(uids), 100):
            with contextlib.suppress(Exception):
                fetched = await app.get_users(uids[i : i + 100])
                if not isinstance(fetched, list):
                    fetched = [fetched]
                for u in fetched:
                    if u:
                        users_map[u.id] = u

        msg_lines = ["🎧 <b>VC Members Info:</b>\n"]
        total_p = len(participants)
        for idx, p in enumerate(participants):
            if len("\n".join(msg_lines)) > 3800:
                msg_lines.append(f"... and {total_p - idx} more participants.")
                break
            user = users_map.get(p.user_id)
            name = user.mention if user else f"<code>{p.user_id}</code>"

            mute_status = "🔇" if getattr(p, "muted", getattr(p, "is_muted", False)) else "👤"
            screen_status = "🖥️" if getattr(p, "screen_sharing", False) else ""
            volume_level = getattr(p, "volume", "N/A")

            info = f"{mute_status} {name} | 🎚️ {volume_level}"
            if screen_status:
                info += f" | {screen_status}"
            msg_lines.append(info)

        msg_lines.append(f"\n👥 Total: <b>{len(participants)}</b>")
        await message.reply_text("\n".join(msg_lines), parse_mode=ParseMode.HTML)
    except Exception as e:
        await message.reply_text(
            f"❌ Failed to fetch VC info.\n<b>Error:</b> {html.escape(redact_secrets(str(e)))}",
            parse_mode=ParseMode.HTML,
        )
