# Authored By Certified Coders © 2025
import contextlib
import html
import secrets
from pyrogram import filters, enums
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS, BOT_USERNAME


@app.on_message(filters.command(["genpassword", "genpw"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def password(bot, message):
    processing = await message.reply_text("Pʀᴏᴄᴇꜱꜱɪɴɢ...")

    characters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890!@#$%^&*()_+"

    if len(message.command) > 1:
        input_length = message.command[1].strip()
    else:
        input_length = secrets.choice(["5", "6", "7", "8", "9", "10", "12", "14"])

    try:
        length = int(input_length)
        if length < 1 or length > 128:
            with contextlib.suppress(Exception):
                await processing.edit_text("Password length must be between 1 and 128.")
            return
    except ValueError:
        with contextlib.suppress(Exception):
            await processing.edit_text("Please enter a valid positive number for the password length (1-128).")
        return

    generated_password = "".join(secrets.choice(characters) for _ in range(length))

    reply_text = (
        f"<b>Lɪᴍɪᴛ:</b> {length}\n"
        f"<b>Pᴀꜱꜱᴡᴏʀᴅ:</b> <code>{html.escape(generated_password)}</code>"
    )

    bot_u = (getattr(app, "username", None) or BOT_USERNAME or "").strip()
    buttons = (
        InlineKeyboardMarkup([[InlineKeyboardButton("𝗔𝗗𝗗 𝗠𝗘", url=f"https://t.me/{bot_u}?startgroup=true")]])
        if bot_u
        else None
    )

    with contextlib.suppress(Exception):
        await processing.edit_text(reply_text, reply_markup=buttons, parse_mode=enums.ParseMode.HTML)
