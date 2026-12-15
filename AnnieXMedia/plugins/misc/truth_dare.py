# Authored By Certified Coders © 2025
import html
import aiohttp
from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

TRUTH_API = "https://api.truthordarebot.xyz/v1/truth"
DARE_API = "https://api.truthordarebot.xyz/v1/dare"


async def _fetch_and_reply(message: Message, url: str, header: str, err_label: str) -> None:
    try:
        http = await get_http_session()
        async with http.get(url, timeout=aiohttp.ClientTimeout(total=10)) as res:
            if res.status == 200:
                data = await res.json(content_type=None)
                question = html.escape(str((data or {}).get("question") or "No question found."))
                await message.reply_text(
                    f"{header}\n\n{question}",
                    parse_mode=ParseMode.HTML,
                )
            else:
                await message.reply_text(f"❌ Failed to fetch a {err_label} question.")
    except Exception as e:
        LOGGER(__name__).debug("%s error: %s", err_label, e)
        await message.reply_text(f"⚠️ Error occurred while fetching a {err_label} question.")


@app.on_message(filters.command("truth") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def get_truth(client: Client, message: Message):
    await _fetch_and_reply(message, TRUTH_API, "🔎 <b>Truth:</b>", "truth")


@app.on_message(filters.command("dare") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def get_dare(client: Client, message: Message):
    await _fetch_and_reply(message, DARE_API, "🎯 <b>Dare:</b>", "dare")
