# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS, BOT_USERNAME


def hex_to_text(hex_string):
    try:
        text = bytes.fromhex(hex_string).decode("utf-8")
        return text
    except Exception as e:
        return f"Error decoding hex: {str(e)}"


def text_to_hex(text):
    return " ".join(f"{b:02x}" for b in text.encode("utf-8"))


@app.on_message(filters.command("encode") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def encode_text(_, message):
    parts = (message.text or message.caption or "").split(None, 1)
    if len(parts) > 1 and parts[1].strip():
        input_text = parts[1][:1200]
        hex_representation = text_to_hex(input_text)
        bot_user = html.escape(getattr(app, "username", None) or BOT_USERNAME or "")

        response_text = (
            f"𝗜𝗻𝗽𝘂𝘁 𝗧𝗲𝘅𝘁 ➪\n{html.escape(input_text)}\n\n"
            f"𝗛𝗲𝘅 𝗥𝗲𝗽𝗿𝗲𝘀𝗲𝗻𝘁𝗮𝘁𝗶𝗼𝗻 ➪\n<code>{html.escape(hex_representation)}</code>\n\n"
            f"𝗕𝗬 ➪ @{bot_user}"
        )

        await message.reply_text(response_text[:4096], parse_mode=ParseMode.HTML)
    else:
        await message.reply_text(
            "Please provide text to encode.\nUsage: <code>/encode Hello</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(filters.command("decode") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def decode_hex(_, message):
    parts = (message.text or message.caption or "").split(None, 1)
    if len(parts) > 1 and parts[1].strip():
        hex_input = "".join(parts[1].split())[:3000]
        decoded_text = hex_to_text(hex_input)
        bot_user = html.escape(getattr(app, "username", None) or BOT_USERNAME or "")

        response_text = (
            f"𝗛𝗲𝘅 𝗜𝗻𝗽𝘂𝘁 ➪\n<code>{html.escape(hex_input)}</code>\n\n"
            f"𝗗𝗲𝗰𝗼𝗱𝗲𝗱 𝗧𝗲𝘅𝘁 ➪\n<code>{html.escape(decoded_text)}</code>\n\n"
            f"𝗕𝗬 ➪ @{bot_user}"
        )

        await message.reply_text(response_text[:4096], parse_mode=ParseMode.HTML)
    else:
        await message.reply_text(
            "Please provide hex to decode.\nUsage: <code>/decode 48656c6c6f</code>",
            parse_mode=ParseMode.HTML,
        )
