# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
import random
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


def get_random_message(love_percentage):
    if love_percentage <= 30:
        return random.choice([
            "Love is in the air but needs a little spark.",
            "A good start but there's room to grow.",
            "It's just the beginning of something beautiful."
        ])
    elif love_percentage <= 70:
        return random.choice([
            "A strong connection is there. Keep nurturing it.",
            "You've got a good chance. Work on it.",
            "Love is blossoming, keep going."
        ])
    else:
        return random.choice([
            "Wow! It's a match made in heaven!",
            "Perfect match! Cherish this bond.",
            "Destined to be together. Congratulations!"
        ])


@app.on_message(filters.command("love", prefixes="/") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def love_command(client, message):
    raw_text = message.text or message.caption or ""
    if not raw_text:
        return
    parts = raw_text.split()
    args = parts[1:]
    if len(args) >= 2:
        name1 = html.escape(args[0].strip())
        name2 = html.escape(args[1].strip())

        love_percentage = random.randint(10, 100)
        love_message = get_random_message(love_percentage)

        response = f"{name1} 💕 + {name2} 💕 = <b>{love_percentage}%</b>\n\n{html.escape(love_message)}"
    else:
        response = "Please enter two names after /love command.\nExample: <code>/love Alice Bob</code>"

    await message.reply_text(response, parse_mode=ParseMode.HTML)
