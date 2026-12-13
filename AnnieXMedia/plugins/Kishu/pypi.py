# Authored By Certified Coders © 2025
import contextlib
import html
import re
import aiohttp
from pyrogram import filters
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


async def get_pypi_info(package_name: str):
    try:
        api_url = f"https://pypi.org/pypi/{package_name}/json"
        client = await get_http_session()
        async with client.get(api_url, timeout=aiohttp.ClientTimeout(total=10)) as response:
            if response.status == 200:
                return await response.json(content_type=None)
    except Exception as e:
        LOGGER(__name__).debug(f"Error fetching PyPI information: {e}")
    return None


@app.on_message(filters.command("pypi") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def pypi_info_command(client, message):
    if len(message.command) < 2:
        return await message.reply_text(
            "<b>❌ Please provide a Python package name.</b>\n\nExample: <code>/pypi requests</code>",
            parse_mode=ParseMode.HTML,
        )

    package_name = message.command[1].strip()
    if not re.match(r"^[A-Za-z0-9._-]{1,100}$", package_name):
        return await message.reply_text("❌ Invalid Python package name.")

    status = await message.reply_text("🔎 Fetching PyPI information...")
    pypi_info = await get_pypi_info(package_name)

    if pypi_info and "info" in pypi_info:
        info = pypi_info["info"]
        project_urls = info.get("project_urls") or {}
        project_url = (
            project_urls.get("Homepage")
            or info.get("home_page")
            or f"https://pypi.org/project/{package_name}/"
        )
        if not str(project_url).startswith(("http://", "https://")):
            project_url = f"https://pypi.org/project/{package_name}/"

        safe_name = html.escape(str(info.get("name", package_name)))
        safe_ver = html.escape(str(info.get("version", "N/A")))
        safe_sum = html.escape(str(info.get("summary") or "No description provided.")[:600])
        safe_url = html.escape(str(project_url))

        info_message = (
            f"📦 <b>Package Name:</b> <code>{safe_name}</code>\n"
            f"🆕 <b>Latest Version:</b> <code>{safe_ver}</code>\n"
            f"📝 <b>Description:</b> {safe_sum}\n"
            f'🔗 <b>Project URL:</b> <a href="{safe_url}">Click here</a>'
        )

        with contextlib.suppress(Exception):
            await status.edit_text(info_message, parse_mode=ParseMode.HTML, disable_web_page_preview=True)
    else:
        with contextlib.suppress(Exception):
            await status.edit_text(
                "<b>❌ Package not found on PyPI.</b>\n"
                "Please check the spelling and try again.",
                parse_mode=ParseMode.HTML,
            )
