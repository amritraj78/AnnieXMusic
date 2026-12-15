# Authored By Certified Coders © 2025
import html
import io
import asyncio
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


def generate_qr_code(text):
    import qrcode

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(text)
    qr.make(fit=True)

    img = qr.make_image(fill_color="white", back_color="black")
    img_bytes = io.BytesIO()
    try:
        img.save(img_bytes, format="PNG")
        img_bytes.seek(0)
        return img_bytes
    finally:
        if hasattr(img, "close"):
            img.close()


@app.on_message(filters.command("qr") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def qr_handler(client, message: Message):
    parts = (message.text or message.caption or "").split(None, 1)
    if len(parts) > 1 and parts[1].strip():
        input_text = parts[1].strip()
        if len(input_text) > 1000:
            return await message.reply_text("❌ Input text too long (max 1000 characters).")
        qr_image = None
        try:
            qr_image = await asyncio.to_thread(generate_qr_code, input_text)
            await message.reply_photo(qr_image, caption="📷 Here's your QR Code")
        except Exception as e:
            await message.reply_text(
                f"❌ Failed to generate QR code: <code>{html.escape(str(e))}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            if qr_image is not None:
                qr_image.close()
    else:
        await message.reply_text(
            "❌ Please provide the text for the QR code.\n\nExample: <code>/qr https://github.com/</code>",
            parse_mode=ParseMode.HTML,
        )
