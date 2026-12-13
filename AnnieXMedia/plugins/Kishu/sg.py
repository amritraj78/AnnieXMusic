# Authored By Certified Coders © 2025
import asyncio
import html
import random

from pyrogram import Client, filters, enums
from pyrogram.types import Message
from pyrogram.raw.functions.messages import DeleteHistory

from AnnieXMedia import userbot as us, app
from AnnieXMedia.core.userbot import assistants
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


_sg_lock = asyncio.Lock()


@app.on_message(filters.command("sg") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def sg(client: Client, message: Message):
    if not assistants or 1 not in assistants or not getattr(us, "one", None):
        return await message.reply("❌ No active userbot assistant found!")

    ubot = us.one
    if not getattr(ubot, "is_connected", False):
        return await message.reply("❌ Assistant userbot is currently offline.")

    status_msg = await message.reply("👀")

    try:
        parts = (message.text or message.caption or "").split()
        replied = (
            message.reply_to_message
            if message.reply_to_message
            and not getattr(message.reply_to_message, "forum_topic_created", None)
            else None
        )
        if len(parts) >= 2:
            target_input = parts[1].strip()
            if target_input.lstrip("-").isdigit():
                target_user_id = int(target_input)
            else:
                user = await client.get_users(target_input)
                if isinstance(user, list):
                    user = user[0] if user else None
                if not user:
                    raise ValueError("User not found")
                target_user_id = user.id
        elif replied:
            if not replied.from_user:
                return await status_msg.edit("❌ Cannot get history for channel or anonymous message.")
            target_user_id = replied.from_user.id
        else:
            return await status_msg.edit(
                "❌ Usage: <code>/sg</code> username / id / reply",
                parse_mode=enums.ParseMode.HTML,
            )
    except Exception:
        return await status_msg.edit("❌ Invalid user. Please reply to a user or provide a valid username/id.")

    sangmata_bots = ["sangmata_bot", "sangmata_beta_bot"]
    sg_bot = random.choice(sangmata_bots)

    async with _sg_lock:
        try:
            sent_msg = await ubot.send_message(sg_bot, str(target_user_id))
        except Exception as e:
            return await status_msg.edit(
                f"❌ Failed to contact @{sg_bot}\n<code>{html.escape(str(e))}</code>",
                parse_mode=enums.ParseMode.HTML,
            )

        try:
            await asyncio.sleep(2.0)

            found = False
            async for stalk in ubot.get_chat_history(sg_bot, limit=6):
                if stalk.id > sent_msg.id and stalk.text:
                    await message.reply(stalk.text, parse_mode=enums.ParseMode.DISABLED)
                    found = True
                    break

            if not found:
                await message.reply("🤖 Bot didn't return any username history.")
        finally:
            try:
                peer = await ubot.resolve_peer(sg_bot)
                await ubot.invoke(DeleteHistory(peer=peer, max_id=0, revoke=False))
            except Exception:
                pass
            try:
                await status_msg.delete()
            except Exception:
                pass
