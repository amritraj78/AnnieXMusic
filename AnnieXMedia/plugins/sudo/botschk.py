# Authored By Certified Coders © 2025
import asyncio
import html
from datetime import datetime
from pyrogram import filters
from pyrogram.enums import ParseMode
from AnnieXMedia import app, userbot
from config import BOT_USERNAME, OWNER_ID

_botschk_lock = asyncio.Lock()


@app.on_message(filters.command("botschk") & filters.group)
async def check_bots_command(client, message):
    if not message.from_user or message.from_user.id != OWNER_ID:
        return await message.reply_text("🚫 You are not authorized to use this command.")

    client_ub = next(
        (
            slot
            for slot in (userbot.one, userbot.two, userbot.three, userbot.four, userbot.five)
            if slot is not None and getattr(slot, "is_connected", False)
        ),
        None,
    )
    if not client_ub:
        return await message.reply_text("❌ No connected assistant is available right now.")

    try:
        processing_msg = await message.reply_photo(
            photo="https://graph.org/file/e6b215db83839e8edf831.jpg",
            caption="<b>ᴄʜᴇᴄᴋɪɴɢ ʙᴏᴛs sᴛᴀᴛs ᴀʟɪᴠᴇ ᴏʀ ᴅᴇᴀᴅ...</b>",
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        processing_msg = await message.reply_text(
            "<b>ᴄʜᴇᴄᴋɪɴɢ ʙᴏᴛs sᴛᴀᴛs ᴀʟɪᴠᴇ ᴏʀ ᴅᴇᴀᴅ...</b>",
            parse_mode=ParseMode.HTML,
        )

    start_time = datetime.now()

    bot_targets = [getattr(app, "username", None) or BOT_USERNAME]
    if len(message.command) > 1:
        bot_targets = [u.lstrip("@") for u in message.command[1:11]]

    response = "<b>ʙᴏᴛs sᴛᴀᴛᴜs ᴅᴇᴀᴅ ᴏʀ ᴀʟɪᴠᴇ ᴄʜᴇᴄᴋᴇʀ</b>\n\n"

    async with _botschk_lock:
        for bot_username in bot_targets:
            safe_u = html.escape(str(bot_username or ""))
            try:
                bot = await client_ub.get_users(bot_username)
                await asyncio.sleep(0.5)
                await client_ub.send_message(bot.id, "/start")
                await asyncio.sleep(3)

                async for bot_message in client_ub.get_chat_history(bot.id, limit=1):
                    status = "ᴏɴʟɪɴᴇ ✨" if bot_message.from_user and bot_message.from_user.id == bot.id else "ᴏғғʟɪɴᴇ ❄"
                    bot_label = html.escape(str(getattr(bot, "first_name", None) or safe_u))
                    response += (
                        f"╭⎋ <a href='tg://user?id={bot.id}'>{bot_label}</a>\n"
                        f"╰⊚ <b>sᴛᴀᴛᴜs: {status}</b>\n\n"
                    )
            except Exception:
                response += f"╭⎋ @{safe_u}\n╰⊚ <b>sᴛᴀᴛᴜs: ᴇʀʀᴏʀ ❌</b>\n\n"

    last_checked_time = start_time.strftime("%Y-%m-%d")
    full_text = f"{response}⏲️ ʟᴀsᴛ ᴄʜᴇᴄᴋ: <code>{last_checked_time}</code>"
    is_media = bool(getattr(processing_msg, "photo", None) or getattr(processing_msg, "video", None))
    try:
        if is_media:
            await processing_msg.edit_caption(full_text[:1024], parse_mode=ParseMode.HTML)
        else:
            await processing_msg.edit_text(full_text[:4096], parse_mode=ParseMode.HTML)
    except Exception:
        await message.reply_text(full_text[:4096], parse_mode=ParseMode.HTML)
