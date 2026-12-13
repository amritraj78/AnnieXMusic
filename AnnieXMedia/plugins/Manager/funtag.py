# Authored By Certified Coders © 2025
import asyncio
import html
import random
from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.errors import (
    ChannelPrivate,
    ChatAdminRequired,
    ChatWriteForbidden,
    FloodWait,
)
from AnnieXMedia import app
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.admin_check import is_admin
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.plugins.misc.funtag_messages import (
    GN_MESSAGES,
    GM_MESSAGES,
    HI_MESSAGES,
    QUOTES,
    SHAYARI,
    TAG_ALL,
)
from config import BANNED_USERS

spam_chats: set[int] = set()
active_tags: dict[int, str] = {}
_tag_tasks: dict[int, asyncio.Task] = {}
_stopped_manually: set[int] = set()


async def _run_mention_loop(client, chat_id: int, message_pool: list[str]):
    try:
        async for member in client.get_chat_members(chat_id):
            if chat_id not in spam_chats:
                break
            u = getattr(member, "user", None)
            if not u or u.is_bot:
                continue
            safe_name = html.escape((u.first_name or "User").strip() or "User")
            raw_msg = random.choice(message_pool).replace("**", "").strip()
            safe_msg = html.escape(raw_msg)
            try:
                await client.send_message(
                    chat_id,
                    f'<a href="tg://user?id={u.id}">{safe_name}</a> <b>{safe_msg}</b>',
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
                await asyncio.sleep(4)
            except FloodWait as e:
                await asyncio.sleep(min(int(e.value), 60))
            except asyncio.CancelledError:
                raise
            except (ChannelPrivate, ChatAdminRequired, ChatWriteForbidden):
                break
            except Exception as e:
                LOGGER(__name__).debug("Error tagging user in %s: %s", chat_id, e)
                continue
    except asyncio.CancelledError:
        pass
    finally:
        if _tag_tasks.get(chat_id) is asyncio.current_task():
            manual = chat_id in _stopped_manually
            _stopped_manually.discard(chat_id)
            spam_chats.discard(chat_id)
            active_tags.pop(chat_id, None)
            _tag_tasks.pop(chat_id, None)
            if not manual:
                try:
                    await client.send_message(chat_id, "✅ ᴛᴀɢɢɪɴɢ sᴇssɪᴏɴ ᴇɴᴅᴇᴅ.")
                except Exception:
                    pass


async def mention_members(client, message, message_pool, stop_cmd):
    chat_id = message.chat.id

    if message.chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP, ChatType.FORUM):
        return await message.reply_text("❗ ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ ᴡᴏʀᴋs ᴏɴʟʏ ɪɴ ɢʀᴏᴜᴘs.")

    if not await is_admin(message):
        return await message.reply_text("🚫 ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ ᴜsᴇ ᴛʜɪs ᴄᴏᴍᴍᴀɴᴅ.")

    if chat_id in spam_chats:
        stop_command = active_tags.get(chat_id, "tagstop")
        return await message.reply_text(
            f"⚠️ ᴀ ᴛᴀɢɢɪɴɢ sᴇssɪᴏɴ ɪs ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ.\n"
            f"➤ ᴜsᴇ /{stop_command} ᴛᴏ sᴛᴏᴘ ɪᴛ."
        )

    _stopped_manually.discard(chat_id)
    spam_chats.add(chat_id)
    active_tags[chat_id] = stop_cmd
    _tag_tasks[chat_id] = spawn_task(
        _run_mention_loop(client, chat_id, message_pool),
        name=f"funtag_{chat_id}",
    )


_TAG_FILTERS = ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot


@app.on_message(filters.command("gntag", prefixes=["/", "!"]) & _TAG_FILTERS)
@capture_err
async def gntag(client, message):
    await mention_members(client, message, GN_MESSAGES, "gnstop")


@app.on_message(filters.command("gmtag", prefixes=["/", "!"]) & _TAG_FILTERS)
@capture_err
async def gmtag(client, message):
    await mention_members(client, message, GM_MESSAGES, "gmstop")


@app.on_message(filters.command("hitag", prefixes=["/", "!"]) & _TAG_FILTERS)
@capture_err
async def hitag(client, message):
    await mention_members(client, message, HI_MESSAGES, "histop")


@app.on_message(filters.command("lifetag", prefixes=["/", "!"]) & _TAG_FILTERS)
@capture_err
async def lifetag(client, message):
    await mention_members(client, message, QUOTES, "lifestop")


@app.on_message(filters.command("shayari", prefixes=["/", "!"]) & _TAG_FILTERS)
@capture_err
async def shayari_tag(client, message):
    await mention_members(client, message, SHAYARI, "shayarioff")


@app.on_message(filters.command("tagall", prefixes=["/", "!"]) & _TAG_FILTERS)
@capture_err
async def tag_all(client, message):
    await mention_members(client, message, TAG_ALL, "tagoff")


@app.on_message(
    filters.command(
        ["gmstop", "gnstop", "histop", "lifestop", "shayarioff", "tagoff", "tagstop"],
        prefixes=["/", "!"],
    )
    & filters.group
    & _TAG_FILTERS
)
@capture_err
async def stop_tagging(client, message):
    chat_id = message.chat.id

    if not await is_admin(message):
        return await message.reply_text("🚫 ᴏɴʟʏ ᴀᴅᴍɪɴs ᴄᴀɴ sᴛᴏᴘ ᴛᴀɢɢɪɴɢ.")

    if chat_id not in spam_chats:
        return await message.reply_text("⚠️ ɴᴏ ᴀᴄᴛɪᴠᴇ ᴛᴀɢɢɪɴɢ sᴇssɪᴏɴ ғᴏᴜɴᴅ.")

    _stopped_manually.add(chat_id)
    spam_chats.discard(chat_id)
    active_tags.pop(chat_id, None)
    task = _tag_tasks.get(chat_id)
    if task and not task.done():
        task.cancel()
    await message.reply_text("✅ ᴍᴇɴᴛɪᴏɴɪɴɢ sᴛᴏᴘᴘᴇᴅ sᴜᴄᴄᴇssғᴜʟʟʏ.")
