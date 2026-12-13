# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram import filters, Client
from pyrogram.enums import ParseMode
from pyrogram.errors import ChannelInvalid, ChannelPrivate, ChatIdInvalid, FloodWait, PeerIdInvalid
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, LinkPreviewOptions

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import (
    get_active_chats,
    get_active_video_chats,
    remove_active_chat,
    remove_active_video_chat,
)
from AnnieXMedia.utils.errors import capture_err

_PERMANENT_CHAT_ERRORS = (ChannelInvalid, ChannelPrivate, PeerIdInvalid, ChatIdInvalid)


async def _format_active_list(
    message: Message,
    fetch_fn,
    remove_fn,
    loading_text: str,
    empty_text: str,
    header_text: str,
    include_id: bool = False,
):
    from unidecode import unidecode

    mystic = await message.reply_text(loading_text, parse_mode=ParseMode.HTML)
    served_chats = await fetch_fn()
    text = ""
    j = 0
    sem = asyncio.Semaphore(10)

    async def _fetch_chat_line(x: int):
        async with sem:
            try:
                chat = await app.get_chat(x)
                title = html.escape(unidecode(chat.title or "Chat").upper())
                if chat.username:
                    link = f'<a href="https://t.me/{html.escape(chat.username)}">{title}</a>'
                else:
                    link = title
                suffix = f" [<code>{x}</code>]" if include_id else ""
                return f"{link}{suffix}"
            except _PERMANENT_CHAT_ERRORS:
                await remove_fn(x)
                return None
            except FloodWait as fw:
                await asyncio.sleep(min(int(fw.value), 10))
                return f"<code>{x}</code>"
            except Exception:
                return f"<code>{x}</code>"

    results = await asyncio.gather(*(_fetch_chat_line(x) for x in served_chats))
    for body in results:
        if body is None:
            continue
        line = f"<b>{j + 1}.</b> {body}\n"
        if len(text) + len(line) < 3800:
            text += line
        j += 1

    if not text:
        await mystic.edit_text(empty_text, parse_mode=ParseMode.HTML)
    else:
        await mystic.edit_text(
            f"{header_text}\n\n{text}",
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )


@app.on_message(
    filters.command(["activevc", "activevoice", "vc"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def activevc(_, message: Message):
    await _format_active_list(
        message,
        get_active_chats,
        remove_active_chat,
        "» ɢᴇᴛᴛɪɴɢ ᴀᴄᴛɪᴠᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛs ʟɪsᴛ...",
        f"» ɴᴏ ᴀᴄᴛɪᴠᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛs ᴏɴ {app.mention}.",
        "<b>» ʟɪsᴛ ᴏғ ᴄᴜʀʀᴇɴᴛʟʏ ᴀᴄᴛɪᴠᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛs :</b>",
        include_id=False,
    )


@app.on_message(
    filters.command(["activev", "activevideo", "avc"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def activevi_(_, message: Message):
    await _format_active_list(
        message,
        get_active_video_chats,
        remove_active_video_chat,
        "» ɢᴇᴛᴛɪɴɢ ᴀᴄᴛɪᴠᴇ ᴠɪᴅᴇᴏ ᴄʜᴀᴛs ʟɪsᴛ...",
        f"» ɴᴏ ᴀᴄᴛɪᴠᴇ ᴠɪᴅᴇᴏ ᴄʜᴀᴛs ᴏɴ {app.mention}.",
        "<b>» ʟɪsᴛ ᴏғ ᴄᴜʀʀᴇɴᴛʟʏ ᴀᴄᴛɪᴠᴇ ᴠɪᴅᴇᴏ ᴄʜᴀᴛs :</b>",
        include_id=True,
    )


@app.on_message(
    filters.command(["ac", "av"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def active_count(client: Client, message: Message):
    ac_audio = str(len(await get_active_chats()))
    ac_video = str(len(await get_active_video_chats()))
    await message.reply_text(
        f"✫ <b><u>ᴀᴄᴛɪᴠᴇ ᴄʜᴀᴛs ɪɴғᴏ</u></b> :\n\nᴠᴏɪᴄᴇ : {ac_audio}\nᴠɪᴅᴇᴏ  : {ac_video}",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("✯ ᴄʟᴏsᴇ ✯", callback_data="close")]]
        ),
    )
