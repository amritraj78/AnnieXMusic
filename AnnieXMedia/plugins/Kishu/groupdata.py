# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import time
from datetime import datetime
from asyncio import sleep

from pyrogram import filters, enums
from pyrogram.types import LinkPreviewOptions, Message

from AnnieXMedia import app
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


async def _delete_warn_later(warn: Message) -> None:
    await sleep(5)
    with contextlib.suppress(Exception):
        await warn.delete()


@app.on_message(filters.group & filters.command(["groupdata"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot, group=2)
@capture_err
async def groupdata_handler(client, message: Message):
    start_time = time.perf_counter()

    is_admin = False
    if message.sender_chat and message.sender_chat.id == message.chat.id:
        is_admin = True
    elif message.from_user:
        try:
            member = await client.get_chat_member(message.chat.id, message.from_user.id)
            if member.status in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER):
                is_admin = True
        except Exception:
            pass

    if not is_admin:
        warn = await message.reply_text("🚫 ONLY ADMINS CAN USE THIS!")
        spawn_task(_delete_warn_later(warn), name="groupdata_warn_del")
        return

    status = await message.reply_text("🔍 Gathering group stats...")

    stats = {
        "banned": 0,
        "deleted": 0,
        "bots": 0,
        "premium": 0,
        "restricted": 0,
        "fake": 0,
        "admins": 0,
        "uncached": 0,
    }

    async def _get_total() -> int:
        try:
            return await client.get_chat_members_count(message.chat.id)
        except Exception:
            return 0

    async def _count_banned() -> None:
        try:
            async for _ in client.get_chat_members(message.chat.id, filter=enums.ChatMembersFilter.BANNED):
                stats["banned"] += 1
        except Exception:
            pass

    async def _scan_all() -> None:
        try:
            async for member in client.get_chat_members(message.chat.id):
                if getattr(member, "status", None) in (
                    enums.ChatMemberStatus.ADMINISTRATOR,
                    enums.ChatMemberStatus.OWNER,
                ):
                    stats["admins"] += 1

                u = getattr(member, "user", None)
                if not u:
                    continue

                if u.is_deleted:
                    stats["deleted"] += 1
                    continue

                if u.is_bot:
                    stats["bots"] += 1
                    continue

                if getattr(u, "is_premium", False):
                    stats["premium"] += 1

                if getattr(member, "status", None) == enums.ChatMemberStatus.RESTRICTED:
                    stats["restricted"] += 1

                if (u.username is None) and (u.first_name is not None) and (len(u.first_name) <= 2):
                    stats["fake"] += 1
                else:
                    stats["uncached"] += 1
        except Exception:
            pass

    total_members, _, _ = await asyncio.gather(_get_total(), _count_banned(), _scan_all())

    end_time = time.perf_counter()
    took = f"{end_time - start_time:.2f}"
    now = datetime.now().strftime("%d %b %Y • %H:%M")
    title = html.escape(message.chat.title or "This Group")

    text = (
        f"<b>📊 Group Data Report</b>\n"
        f"<i>{now}</i>\n"
        f"────────────────────────\n"
        f"<b>🧩 Group</b>: {title}\n"
        f"<b>👥 Members</b>: <code>{total_members:,}</code>\n"
        f"────────────────────────\n"
        f"<b>👮 Admins</b>: <code>{stats['admins']:,}</code>\n"
        f"<b>🤖 Bots</b>: <code>{stats['bots']:,}</code>\n"
        f"<b>🧟 Zombies</b>: <code>{stats['deleted']:,}</code>\n"
        f"<b>🚫 Banned</b>: <code>{stats['banned']:,}</code>\n"
        f"<b>🎁 Premium</b>: <code>{stats['premium']:,}</code>\n"
        f"<b>🔒 Restricted</b>: <code>{stats['restricted']:,}</code>\n"
        f"<b>👻 Fake</b>: <code>{stats['fake']:,}</code>\n"
        f"────────────────────────\n"
        f"<b>⏱ Time taken</b>: <code>{took}s</code>"
    )

    with contextlib.suppress(Exception):
        await status.edit(
            text=text,
            parse_mode=enums.ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
