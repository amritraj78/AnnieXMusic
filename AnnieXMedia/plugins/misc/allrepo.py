# Authored By Certified Coders © 2025
import html
import aiohttp
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import LinkPreviewOptions, Message
from AnnieXMedia import app
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import validate_github_username
from config import BANNED_USERS


def _chunk_blocks(blocks: list[str], limit: int = 4000) -> list[str]:
    chunks: list[str] = []
    cur = ""
    for block in blocks:
        sep = "\n\n" if cur else ""
        if cur and len(cur) + len(sep) + len(block) > limit:
            chunks.append(cur)
            cur = block[:limit]
        else:
            cur = f"{cur}{sep}{block}"
    if cur:
        chunks.append(cur)
    return chunks


@app.on_message(filters.command("allrepo") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def all_repo_command(client: Client, message: Message):
    if len(message.command) < 2:
        return await message.reply_text(
            "❌ Please enter a GitHub username.\n\nExample: <code>/allrepo amritraj78</code>",
            parse_mode=ParseMode.HTML,
        )

    username = validate_github_username(message.command[1])
    if not username:
        return await message.reply_text("❌ Invalid GitHub username format.")

    try:
        chunks = await get_all_repository_info(username)

        if not chunks:
            return await message.reply_text("❌ No public repositories found or user does not exist.")

        for chunk in chunks:
            await message.reply_text(
                chunk,
                parse_mode=ParseMode.HTML,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )

    except Exception as e:
        LOGGER(__name__).warning(f"Error in /allrepo: {e}")
        await message.reply_text("⚠️ An error occurred while fetching repositories.")


async def get_all_repository_info(username: str) -> list[str] | None:
    url = f"https://api.github.com/users/{username}/repos"
    session = await get_http_session()
    async with session.get(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "AnnieXMusic"},
        timeout=aiohttp.ClientTimeout(total=10),
    ) as response:
        if response.status != 200:
            return None
        try:
            data = await response.json()
        except Exception:
            return None

    if not isinstance(data, list) or not data:
        return None

    blocks = [f'👤 <a href="https://github.com/{html.escape(username)}">View GitHub Profile</a>']
    for repo in data[:100]:
        if not isinstance(repo, dict):
            continue
        rname = html.escape(str(repo.get("name") or "repo")[:120])
        rurl = str(repo.get("html_url") or "")
        if rurl.startswith(("http://", "https://")):
            title_part = f'🖇 <b><a href="{html.escape(rurl)}">{rname}</a></b>'
        else:
            title_part = f"🖇 <b>{rname}</b>"
        stars = int(repo.get("stargazers_count") or 0)
        forks = int(repo.get("forks_count") or 0)
        desc = html.escape(str(repo.get("description") or "No description")[:300])
        blocks.append(
            f"{title_part}\n⭐ Stars: <code>{stars}</code> | 🍴 Forks: <code>{forks}</code>\n📄 {desc}"
        )

    return _chunk_blocks(blocks, limit=3900)
