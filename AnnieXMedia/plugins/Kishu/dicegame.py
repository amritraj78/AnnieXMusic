# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

_GAME_EMOJIS = {
    "dice": "🎲",
    "dart": "🎯",
    "basket": "🏀",
    "jackpot": "🎰",
    "ball": "🎳",
    "football": "⚽",
}


def _get_mention(message):
    return message.from_user.mention if message.from_user else "ᴘʟᴀʏᴇʀ"


@app.on_message(filters.command(list(_GAME_EMOJIS)) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def play_emoji_game(bot, message):
    """Send a Telegram animated dice/game emoji, let animation finish, and reply with score."""
    cmd = message.command[0].lower() if message.command else ""
    emoji = _GAME_EMOJIS.get(cmd)
    if not emoji:
        return
    try:
        sent = await bot.send_dice(message.chat.id, emoji)
        score = sent.dice.value if getattr(sent, "dice", None) else "?"
        await asyncio.sleep(3.5)
        await message.reply_text(
            f"{emoji} ʜᴇʏ {_get_mention(message)}, ʏᴏᴜʀ ꜱᴄᴏʀᴇ ɪꜱ : <b>{score}</b>",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(
            f"❌ ᴇʀʀᴏʀ : <code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )


