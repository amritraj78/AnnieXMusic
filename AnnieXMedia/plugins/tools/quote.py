# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
from io import BytesIO
import aiohttp
from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message
from AnnieXMedia import app
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

_QUOTE_HEADERS = {
    "Accept-Language": "id-ID",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/107.0.0.0 Safari/537.36",
}
_MAX_QUOTE_BYTES = 15 * 1024 * 1024
# ------------------------------------------------------------------------
class QuotlyException(Exception):
    pass
# --------------------------------------------------------------------------
async def get_message_sender_id(ctx: Message):
    if ctx.forward_date:
        if ctx.forward_sender_name:
            return 1
        elif ctx.forward_from:
            return ctx.forward_from.id
        elif ctx.forward_from_chat:
            return ctx.forward_from_chat.id
        else:
            return 1
    elif ctx.from_user:
        return ctx.from_user.id
    elif ctx.sender_chat:
        return ctx.sender_chat.id
    else:
        return 1
# -----------------------------------------------------------------------------------------
async def get_message_sender_name(ctx: Message):
    if ctx.forward_date:
        if ctx.forward_sender_name:
            return ctx.forward_sender_name
        elif ctx.forward_from:
            return (
                f"{ctx.forward_from.first_name} {ctx.forward_from.last_name}"
                if ctx.forward_from.last_name
                else ctx.forward_from.first_name
            )
        elif ctx.forward_from_chat:
            return ctx.forward_from_chat.title
        else:
            return ""
    elif ctx.from_user:
        if ctx.from_user.last_name:
            return f"{ctx.from_user.first_name} {ctx.from_user.last_name}"
        else:
            return ctx.from_user.first_name
    elif ctx.sender_chat:
        return ctx.sender_chat.title
    else:
        return ""
# ---------------------------------------------------------------------------------------------------
async def get_custom_emoji(ctx: Message):
    if ctx.forward_date:
        if ctx.forward_from and getattr(ctx.forward_from, "emoji_status", None):
            return getattr(ctx.forward_from.emoji_status, "custom_emoji_id", "") or ""
        return ""

    if ctx.from_user and getattr(ctx.from_user, "emoji_status", None):
        return getattr(ctx.from_user.emoji_status, "custom_emoji_id", "") or ""
    return ""

# ---------------------------------------------------------------------------------------------------
async def get_message_sender_username(ctx: Message):
    if ctx.forward_date:
        if (
            not ctx.forward_sender_name
            and not ctx.forward_from
            and ctx.forward_from_chat
            and ctx.forward_from_chat.username
        ):
            return ctx.forward_from_chat.username
        elif (
            not ctx.forward_sender_name
            and not ctx.forward_from
            and ctx.forward_from_chat
            or ctx.forward_sender_name
            or not ctx.forward_from
        ):
            return ""
        else:
            return ctx.forward_from.username or ""
    elif ctx.from_user and ctx.from_user.username:
        return ctx.from_user.username
    elif (
        ctx.from_user
        or ctx.sender_chat
        and not ctx.sender_chat.username
        or not ctx.sender_chat
    ):
        return ""
    else:
        return ctx.sender_chat.username
# ------------------------------------------------------------------------
async def get_message_sender_photo(ctx: Message):
    if ctx.forward_date:
        if (
            not ctx.forward_sender_name
            and not ctx.forward_from
            and ctx.forward_from_chat
            and ctx.forward_from_chat.photo
        ):
            return {
                "small_file_id": ctx.forward_from_chat.photo.small_file_id,
                "small_photo_unique_id": ctx.forward_from_chat.photo.small_photo_unique_id,
                "big_file_id": ctx.forward_from_chat.photo.big_file_id,
                "big_photo_unique_id": ctx.forward_from_chat.photo.big_photo_unique_id,
            }
        elif (
            not ctx.forward_sender_name
            and not ctx.forward_from
            and ctx.forward_from_chat
            or ctx.forward_sender_name
            or not ctx.forward_from
        ):
            return ""
        else:
            return (
                {
                    "small_file_id": ctx.forward_from.photo.small_file_id,
                    "small_photo_unique_id": ctx.forward_from.photo.small_photo_unique_id,
                    "big_file_id": ctx.forward_from.photo.big_file_id,
                    "big_photo_unique_id": ctx.forward_from.photo.big_photo_unique_id,
                }
                if ctx.forward_from.photo
                else ""
            )
# ---------------------------------------------------------------------------------
    elif ctx.from_user and ctx.from_user.photo:
        return {
            "small_file_id": ctx.from_user.photo.small_file_id,
            "small_photo_unique_id": ctx.from_user.photo.small_photo_unique_id,
            "big_file_id": ctx.from_user.photo.big_file_id,
            "big_photo_unique_id": ctx.from_user.photo.big_photo_unique_id,
        }
    elif (
        ctx.from_user
        or ctx.sender_chat
        and not ctx.sender_chat.photo
        or not ctx.sender_chat
    ):
        return ""
    else:
        return {
            "small_file_id": ctx.sender_chat.photo.small_file_id,
            "small_photo_unique_id": ctx.sender_chat.photo.small_photo_unique_id,
            "big_file_id": ctx.sender_chat.photo.big_file_id,
            "big_photo_unique_id": ctx.sender_chat.photo.big_photo_unique_id,
        }
# ---------------------------------------------------------------------------------------------------
async def get_text_or_caption(ctx: Message):
    if ctx.text:
        return ctx.text
    elif ctx.caption:
        return ctx.caption
    else:
        return ""
# ---------------------------------------------------------------------------------------------------
async def pyrogram_to_quotly(messages, is_reply):
    if not isinstance(messages, list):
        messages = [messages]
    payload = {
        "type": "quote",
        "format": "png",
        "backgroundColor": "#1b1429",
        "messages": [],
    }
# ------------------------------------------------------------------------------------------------------------
    for message in messages:
        the_message_dict_to_append = {}
        if message.entities:
            the_message_dict_to_append["entities"] = [
                {
                    "type": entity.type.name.lower(),
                    "offset": entity.offset,
                    "length": entity.length,
                }
                for entity in message.entities
            ]
        elif message.caption_entities:
            the_message_dict_to_append["entities"] = [
                {
                    "type": entity.type.name.lower(),
                    "offset": entity.offset,
                    "length": entity.length,
                }
                for entity in message.caption_entities
            ]
        else:
            the_message_dict_to_append["entities"] = []
        the_message_dict_to_append["chatId"] = await get_message_sender_id(message)
        the_message_dict_to_append["text"] = await get_text_or_caption(message)
        the_message_dict_to_append["avatar"] = True
        the_message_dict_to_append["from"] = {}
        the_message_dict_to_append["from"]["id"] = await get_message_sender_id(message)
        the_message_dict_to_append["from"]["name"] = await get_message_sender_name(
            message
        )
        the_message_dict_to_append["from"][
            "username"
        ] = await get_message_sender_username(message)
        the_message_dict_to_append["from"]["type"] = message.chat.type.name.lower()
        the_message_dict_to_append["from"]["photo"] = await get_message_sender_photo(
            message
        )
        if message.reply_to_message and is_reply:
            the_message_dict_to_append["replyMessage"] = {
                "name": await get_message_sender_name(message.reply_to_message),
                "text": await get_text_or_caption(message.reply_to_message),
                "chatId": await get_message_sender_id(message.reply_to_message),
            }
        else:
            the_message_dict_to_append["replyMessage"] = {}
        payload["messages"].append(the_message_dict_to_append)

    session = await get_http_session()
    async with session.post(
        "https://bot.lyo.su/quote/generate.png",
        json=payload,
        headers=_QUOTE_HEADERS,
        timeout=aiohttp.ClientTimeout(total=20),
    ) as r:
        if r.status < 400:
            raw = await r.content.read(_MAX_QUOTE_BYTES + 1)
            if len(raw) > _MAX_QUOTE_BYTES:
                raise QuotlyException("Generated quote exceeds size limit.")
            return raw
        try:
            err_body = await r.json(content_type=None)
        except Exception:
            err_body = await r.text()
        raise QuotlyException(err_body)
# ------------------------------------------------------------------------------------------

# Helper function to check if an argument is an integer
def isArgInt(txt) -> list:
    count = txt
    try:
        count = int(count)
        return [True, count]
    except ValueError:
        return [False, 0]

# ---------------------------------------------------------------------------------------------------
@app.on_message(filters.command("q") & filters.reply & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def msg_quotly_cmd(self: Client, ctx: Message):
    if not ctx.reply_to_message or getattr(ctx.reply_to_message, "forum_topic_created", None):
        return await ctx.reply_text("❌ Reply to a message to quote it.")
    args = (ctx.text or ctx.caption or "").split()[1:]

    is_reply = False
    count = 1

    for arg in args:
        if arg.lower() == 'r':
            is_reply = True
        else:
            check_arg = isArgInt(arg)
            if check_arg[0]:
                count = check_arg[1]
            else:
                continue  # Ignore invalid arguments

    if count < 1 or count > 10:
        err_msg = await ctx.reply_text("Invalid range")
        await asyncio.sleep(6)
        with contextlib.suppress(Exception):
            await err_msg.delete()
        return
    
    # Send processing message
    processing_msg = await ctx.reply_text("❄️")
    try:
        if count == 1:
            messages = [ctx.reply_to_message]
        else:
            message_ids = list(range(ctx.reply_to_message.id, ctx.reply_to_message.id + count))
            messages = [
                i
                for i in await self.get_messages(
                    chat_id=ctx.chat.id,
                    message_ids=message_ids,
                    replies=-1,
                )
                if i and not getattr(i, "empty", False) and not getattr(i, "media", None)
            ]
        if not messages:
            with contextlib.suppress(Exception):
                await processing_msg.delete()
            return await ctx.reply_text("❌ No text messages found to quote.")
    except Exception:
        with contextlib.suppress(Exception):
            await processing_msg.delete()
        return await ctx.reply_text("🤷🏻‍♂️")
    bio_sticker = None
    try:
        make_quotly = await pyrogram_to_quotly(messages, is_reply=is_reply)
        bio_sticker = BytesIO(make_quotly)
        bio_sticker.name = "misskatyquote_sticker.webp"
        await ctx.reply_sticker(bio_sticker)
    except Exception as e:
        await ctx.reply_text(
            f"ERROR: <code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )
    finally:
        if bio_sticker is not None:
            bio_sticker.close()
        with contextlib.suppress(Exception):
            await processing_msg.delete()
# ---------------------------------------------------------------------------------
