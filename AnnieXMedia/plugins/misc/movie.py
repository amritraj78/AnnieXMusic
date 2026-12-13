# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
import aiohttp
from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


TMDB_API_KEY = os.getenv("TMDB_API_KEY", "").strip()
TMDB_BASE = "https://api.themoviedb.org/3"


@app.on_message(filters.command("movie") & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def movie_command(client: Client, message: Message):
    if len(message.command) < 2:
        return await message.reply_text(
            "❌ Please provide a movie name.\n\nExample: <code>/movie Inception</code>",
            parse_mode=ParseMode.HTML,
        )

    movie_name = " ".join(message.command[1:]).strip()
    api_key = os.getenv("TMDB_API_KEY", TMDB_API_KEY).strip()
    if not api_key:
        return await message.reply_text(
            "⚠️ Movie lookup requires <code>TMDB_API_KEY</code> configured in environment variables.",
            parse_mode=ParseMode.HTML,
        )

    status = await message.reply_text("🔎 Searching for the movie...")

    try:
        info = await get_movie_info(movie_name, api_key)
        with contextlib.suppress(Exception):
            await status.edit_text(info, parse_mode=ParseMode.HTML)
    except Exception as e:
        LOGGER(__name__).warning(f"[Movie Error] {redact_secrets(str(e))}")
        with contextlib.suppress(Exception):
            await status.edit_text("❌ Failed to fetch movie information.")


async def get_movie_info(query: str, api_key: str = "") -> str:
    key = (api_key or os.getenv("TMDB_API_KEY", TMDB_API_KEY)).strip()
    if not key:
        return "⚠️ Movie lookup requires <code>TMDB_API_KEY</code>."
    session = await get_http_session()
    timeout = aiohttp.ClientTimeout(total=10)

    async with session.get(
        f"{TMDB_BASE}/search/movie",
        params={"api_key": key, "query": query},
        timeout=timeout,
    ) as search:
        if search.status != 200:
            return "❌ Movie service unavailable. Try again later."
        try:
            search_data = await search.json(content_type=None)
        except Exception:
            return "❌ Failed to parse movie response."

    results = search_data.get("results") if isinstance(search_data, dict) else None
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        return "❌ Movie not found."

    movie = results[0]
    movie_id = movie.get("id")
    if not movie_id:
        return "❌ Movie not found."

    async def _get_json(url: str) -> dict:
        try:
            async with session.get(url, params={"api_key": key}, timeout=timeout) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    return data if isinstance(data, dict) else {}
        except Exception:
            pass
        return {}

    details_data, cast_data = await asyncio.gather(
        _get_json(f"{TMDB_BASE}/movie/{movie_id}"),
        _get_json(f"{TMDB_BASE}/movie/{movie_id}/credits"),
    )

    actors = ", ".join(
        html.escape(str(actor.get("name", "")))
        for actor in (cast_data.get("cast") or [])[:5]
        if isinstance(actor, dict) and actor.get("name")
    ) or "N/A"

    title = html.escape(str(details_data.get("title") or movie.get("title") or "N/A"))
    release = html.escape(str(details_data.get("release_date") or "N/A"))
    overview = html.escape(str(details_data.get("overview") or "N/A"))
    rating = html.escape(str(details_data.get("vote_average") or "N/A"))
    revenue = details_data.get("revenue", 0)

    revenue_str = f"${revenue:,}" if isinstance(revenue, (int, float)) and revenue > 0 else "Not Available"

    info = (
        f"🎬 <b>Title:</b> {title}\n"
        f"📅 <b>Release Date:</b> {release}\n"
        f"⭐ <b>Rating:</b> {rating}/10\n"
        f"🎭 <b>Top Cast:</b> {actors}\n"
        f"💰 <b>Box Office:</b> {revenue_str}\n\n"
        f"📝 <b>Overview:</b>\n{overview[:2500]}"
    )

    return info[:4000]
