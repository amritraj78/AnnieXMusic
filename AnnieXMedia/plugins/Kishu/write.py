# Authored By Certified Coders © 2025
from datetime import datetime
import contextlib
import html
import io
import aiohttp
from pyrogram import Client, filters, enums
from pyrogram.types import Message
from config import BANNED_USERS, BOT_USERNAME
from AnnieXMedia import app
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.utils.errors import capture_err


@app.on_message(filters.command("write") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def handwrite(_, message: Message):
    replied = (
        message.reply_to_message
        if message.reply_to_message and not getattr(message.reply_to_message, "forum_topic_created", None)
        else None
    )
    replied_txt = (replied.text or replied.caption) if replied else None
    if replied_txt:
        text = replied_txt
    elif len(message.command) > 1:
        parts = (message.text or message.caption or "").split(None, 1)
        if len(parts) < 2:
            return await message.reply_text("❌ Please provide some text to write.")
        text = parts[1]
    else:
        return await message.reply_text(
            "❌ Please provide some text to write.\n\nUse <code>/write your message</code> or reply to a message.",
            parse_mode=enums.ParseMode.HTML,
        )

    text = text[:500]
    msg = await message.reply_text("✍️ Please wait...\nWriting your text...")

    img_buf = None
    image_url = None
    try:
        client = await get_http_session()
        async with client.get(
            "https://apis.xditya.me/write",
            params={"text": text},
            timeout=aiohttp.ClientTimeout(total=15),
        ) as response:
            if response.status != 200:
                raise Exception(f"API Error {response.status}")
            ctype = (response.headers.get("Content-Type") or "").lower()
            image_url = str(response.url)
            if "image/" not in ctype:
                raise ValueError("API did not return an image")
            raw = await response.content.read(5 * 1024 * 1024 + 1)
            if len(raw) > 5 * 1024 * 1024 or not raw:
                raise ValueError("Invalid or oversized image")
            img_buf = io.BytesIO(raw)
            img_buf.name = "write.jpg"
    except Exception:
        with contextlib.suppress(Exception):
            await msg.edit(
                "❌ Failed to generate handwritten text. Try again later.",
                parse_mode=enums.ParseMode.HTML,
            )
        return

    user_mention = message.from_user.mention if message.from_user else "User"
    bot_user = html.escape(getattr(app, "username", None) or BOT_USERNAME or "")
    caption = (
        f"📝 𝒮𝓊𝒸𝒸𝑒𝓈𝓈!\n\n"
        f"✨ 𝒲𝓇𝒾𝓉𝓉𝑒𝓃 𝒷𝓎: <a href=\"https://t.me/{bot_user}\">𝐀𝐍𝐍𝐈𝐄</a>\n"
        f"🥀 𝑅𝑒𝓆𝓊𝑒𝓈𝓉𝑒𝒹 𝒷𝓎: {user_mention}"
    )

    try:
        await msg.delete()
    except Exception:
        pass

    try:
        await message.reply_photo(
            photo=img_buf if img_buf is not None else image_url,
            caption=caption,
            parse_mode=enums.ParseMode.HTML,
        )
    except Exception:
        await message.reply_text(
            f"{caption}\n\n{html.escape(image_url or '')}",
            parse_mode=enums.ParseMode.HTML,
        )
    finally:
        if img_buf is not None:
            img_buf.close()


@app.on_message(filters.command("day") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def date_to_day_command(client: Client, message: Message):
    if len(message.command) < 2:
        return await message.reply_text(
            "❌ Please provide a date in this format: <code>/day 1947-08-15</code>",
            parse_mode=enums.ParseMode.HTML,
        )

    input_date = message.command[1].strip()
    try:
        date_object = datetime.strptime(input_date, "%Y-%m-%d")
        day_of_week = date_object.strftime("%A")

        await message.reply_text(
            f"📆 The day of the week for <code>{html.escape(input_date)}</code> is <b>{day_of_week}</b>.",
            parse_mode=enums.ParseMode.HTML,
        )
    except ValueError:
        await message.reply_text(
            "❌ Invalid date format. Please use: <code>/day YYYY-MM-DD</code>",
            parse_mode=enums.ParseMode.HTML,
        )
