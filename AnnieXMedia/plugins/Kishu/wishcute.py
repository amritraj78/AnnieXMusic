# Authored By Certified Coders © 2025
import html
import random

import aiohttp
from pyrogram import filters, enums
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from AnnieXMedia import app
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS, SUPPORT_CHAT

SUPPORT_BTN = InlineKeyboardMarkup(
    [[InlineKeyboardButton("ꜱᴜᴘᴘᴏʀᴛ", url=SUPPORT_CHAT)]]
)

CUTE_VIDEO = "https://telegra.ph/file/528d0563175669e123a75.mp4"


@app.on_message(filters.command("wish") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def wish(_, m):
    if len(m.command) < 2:
        return await m.reply_text("❌ ᴀᴅᴅ ʏᴏᴜʀ ᴡɪꜱʜ ʙᴀʙʏ 🥀!")

    try:
        client = await get_http_session()
        async with client.get("https://nekos.best/api/v2/happy", timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                raise Exception("API status error")
            api = await resp.json(content_type=None)
            results = api.get("results", [])
            if not results or not isinstance(results[0], dict) or not results[0].get("url"):
                raise Exception("Empty results")
            url = results[0]["url"]
    except Exception:
        return await m.reply_text("⚠️ Couldn't fetch animation, try again later.")

    raw_parts = (m.text or m.caption or "").split(None, 1)
    text = html.escape((raw_parts[1] if len(raw_parts) > 1 else "")[:500])
    wish_count = random.randint(1, 100)
    name = html.escape((m.from_user.first_name if m.from_user else "User") or "User")

    caption = (
        f"✨ ʜᴇʏ {name}!\n"
        f"🪄 ʏᴏᴜʀ ᴡɪꜱʜ: {text}\n"
        f"📊 ᴘᴏꜱꜱɪʙɪʟɪᴛʏ: <b>{wish_count}%</b>"
    )

    try:
        await app.send_animation(
            chat_id=m.chat.id,
            animation=url,
            caption=caption[:1024],
            parse_mode=enums.ParseMode.HTML,
            reply_markup=SUPPORT_BTN,
        )
    except Exception:
        await m.reply_text(
            caption[:4096],
            parse_mode=enums.ParseMode.HTML,
            reply_markup=SUPPORT_BTN,
        )


@app.on_message(filters.command("cute") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cute(_, message):
    replied = (
        message.reply_to_message
        if message.reply_to_message
        and not getattr(message.reply_to_message, "forum_topic_created", None)
        else None
    )
    target = None
    if replied and replied.from_user:
        target = replied.from_user
    elif message.from_user:
        target = message.from_user

    if target:
        safe_name = html.escape(target.first_name or "User")
        mention = f"<a href='tg://user?id={target.id}'>{safe_name}</a>"
    else:
        mention = "User"

    percent = random.randint(1, 100)
    caption = f"🍑 {mention} ɪꜱ <b>{percent}%</b> ᴄᴜᴛᴇ ʙᴀʙʏ 🥀"

    reply_to_id = replied.id if replied else None

    try:
        await app.send_document(
            chat_id=message.chat.id,
            document=CUTE_VIDEO,
            caption=caption,
            parse_mode=enums.ParseMode.HTML,
            reply_markup=SUPPORT_BTN,
            reply_to_message_id=reply_to_id,
        )
    except Exception:
        await message.reply_text(
            caption,
            parse_mode=enums.ParseMode.HTML,
            reply_markup=SUPPORT_BTN,
        )
