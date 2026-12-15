# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
from urllib.parse import quote
import aiohttp
from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardButton as ikb, InlineKeyboardMarkup as ikm, Message
from pyrogram.enums import ChatAction, ParseMode
from AnnieXMedia import app
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import fetch_url_limited, is_safe_http_url
from config import BANNED_USERS


async def _shorten_provider(label: str, endpoint: str) -> tuple[str, str] | None:
    try:
        session = await get_http_session()
        async with session.get(
            endpoint,
            timeout=aiohttp.ClientTimeout(total=8),
            allow_redirects=False,
        ) as resp:
            if resp.status >= 400:
                return None
            short_url = (await resp.text(errors="ignore")).strip()
            if short_url.startswith(("http://", "https://")) and len(short_url) <= 256:
                return label, short_url
    except Exception:
        return None
    return None


async def _shorten_all(link: str) -> list[tuple[str, str]]:
    encoded = quote(link, safe="")
    providers = (
        ("TinyURL", f"https://tinyurl.com/api-create.php?url={encoded}"),
        ("Clck.ru", f"https://clck.ru/--?url={encoded}"),
        ("Dagd", f"https://da.gd/s?url={encoded}"),
    )
    results = await asyncio.gather(*(_shorten_provider(label, ep) for label, ep in providers))
    return [item for item in results if item is not None]


@app.on_message(filters.command("short") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def short_urls(bot: Client, message: Message):
    with contextlib.suppress(Exception):
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)

    if len(message.command) < 2:
        return await message.reply_text(
            "❌ Please provide a link to shorten.\n\n<b>Example:</b> <code>/short https://example.com</code>",
            parse_mode=ParseMode.HTML,
        )

    link = message.command[1].strip()
    if not await is_safe_http_url(link):
        return await message.reply_text("❌ Invalid or restricted URL.")

    try:
        shortened = await _shorten_all(link)
        if not shortened:
            return await message.reply_text("❌ All URL shortener providers failed. Please try again later.")

        buttons = [ikb(f"🔗 {label}", url=short_url) for label, short_url in shortened]
        rows = [buttons[i : i + 2] for i in range(0, len(buttons), 2)]
        markup = ikm(rows)

        await message.reply_text("🔍 Here are your shortened URLs:", reply_markup=markup)

    except Exception as e:
        LOGGER(__name__).warning(f"Shortener error: {e}")
        await message.reply_text("❌ Failed to shorten the link. It might already be shortened or invalid.")


@app.on_message(filters.command("unshort") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def unshort_url(bot: Client, message: Message):
    with contextlib.suppress(Exception):
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)

    if len(message.command) < 2:
        return await message.reply_text(
            "❌ Please provide a shortened link.\n\n<b>Example:</b> <code>/unshort https://bit.ly/example</code>",
            parse_mode=ParseMode.HTML,
        )

    raw_url = message.command[1].strip()

    try:
        ok, status, final_or_err, _ = await fetch_url_limited(
            raw_url,
            max_bytes=4096,
            max_redirects=5,
            timeout=10.0,
            head_only_redirects=True,
        )
        if ok and status == 405:
            ok, status, final_or_err, _ = await fetch_url_limited(
                raw_url,
                max_bytes=65536,
                max_redirects=5,
                timeout=10.0,
                head_only_redirects=False,
            )
        if not ok or not final_or_err.startswith(("http://", "https://")):
            return await message.reply_text(
                f"❌ {html.escape(str(final_or_err))}",
                parse_mode=ParseMode.HTML,
            )

        final_url = final_or_err
        markup = ikm([[ikb("🔗 View Final URL", url=final_url)]])
        await message.reply_text(
            f"✅ <b>Unshortened URL:</b>\n<code>{html.escape(final_url)}</code>",
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
        )

    except Exception as e:
        LOGGER(__name__).warning(f"Unshortener error: {e}")
        await message.reply_text("❌ Failed to unshorten the link. It may be broken or invalid.")
