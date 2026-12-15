# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
import tempfile
import inspect
from uuid import uuid4

from pyrogram import raw, filters
from pyrogram.enums import ParseMode
from pyrogram.errors import StickersetInvalid
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS, BOT_USERNAME


def _cs_kwargs(is_anim: bool, is_vid: bool) -> dict:
    params = inspect.signature(raw.functions.stickers.CreateStickerSet).parameters
    kw = {}
    if is_anim and "animated" in params:
        kw["animated"] = True
    if is_vid and "videos" in params:
        kw["videos"] = True
    return kw


@app.on_message(filters.command(["stickerid", "stid"]) & filters.reply & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def show_ids(_, message):
    replied = message.reply_to_message
    if not replied or getattr(replied, "forum_topic_created", None) or not replied.sticker:
        return await message.reply_text("reply to a sticker")
    st = replied.sticker
    await message.reply_text(
        f"sticker id: <code>{html.escape(st.file_id)}</code>\n"
        f"unique id: <code>{html.escape(st.file_unique_id)}</code>",
        parse_mode=ParseMode.HTML,
    )


@app.on_message(filters.command("stdl") & filters.reply & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def download_sticker(client, message):
    replied = message.reply_to_message
    if not replied or getattr(replied, "forum_topic_created", None) or not replied.sticker:
        return await message.reply_text("Please reply to a sticker.")
    proc = await message.reply_text("➣ downloading…")
    st = replied.sticker
    if (st.file_size or 0) > 20 * 1024 * 1024:
        return await proc.edit("❌ Sticker exceeds 20 MB limit.")
    try:
        with tempfile.TemporaryDirectory() as td:
            path = await replied.download(os.path.join(td, "st"))
            if not path or not os.path.exists(path):
                return await proc.edit("❌ Failed to download sticker.")
            if st.is_animated:
                await proc.edit("➣ sending .tgs…")
                await client.send_document(message.chat.id, path, caption="here's your animated sticker!")
            elif st.is_video:
                await proc.edit("➣ sending video…")
                await client.send_video(message.chat.id, path, supports_streaming=True, caption="here's your video sticker!")
            else:
                await proc.edit("➣ converting to png…")
                out = f"{path}.png"
                def _to_png():
                    from PIL import Image

                    with Image.open(path) as img:
                        img.save(out, "PNG")
                await asyncio.to_thread(_to_png)
                await client.send_photo(message.chat.id, out, caption="here's your static image!")
        try:
            await proc.delete()
        except Exception:
            pass
    except Exception as e:
        with contextlib.suppress(Exception):
            await proc.edit(
                f"❌ Failed to process sticker: <code>{html.escape(str(e))}</code>",
                parse_mode=ParseMode.HTML,
            )


@app.on_message(filters.command("packkang") & filters.reply & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def pack_clone(client, message):
    proc = await message.reply_text("➣ cloning pack…")
    if not message.from_user:
        return await proc.edit("Anonymous/channel messages cannot clone packs.")
    replied = message.reply_to_message
    if not replied or getattr(replied, "forum_topic_created", None):
        return await proc.edit("Please reply to a sticker from a sticker pack.")
    st = replied.sticker
    if not st or not st.set_name:
        return await proc.edit("Please reply to a sticker from a sticker pack.")
    try:
        sset = await client.invoke(
            raw.functions.messages.GetStickerSet(
                stickerset=raw.types.InputStickerSetShortName(short_name=st.set_name), hash=0
            )
        )
        raw_title = message.command[1] if len(message.command) > 1 else f"{message.from_user.first_name}'s pack"
        title = raw_title[:64]
        bot_u = (client.username or (getattr(client, "me", None) and client.me.username) or BOT_USERNAME).lstrip("@").lower()
        short = f"pack_{uuid4().hex[:8]}_by_{bot_u}"
        items = []
        for doc in sset.documents:
            if not isinstance(doc, raw.types.Document):
                continue
            emoji = next(
                (
                    a.alt.strip()
                    for a in doc.attributes
                    if isinstance(a, raw.types.DocumentAttributeSticker) and getattr(a, "alt", "").strip()
                ),
                "🤔",
            )
            items.append(
                raw.types.InputStickerSetItem(
                    document=raw.types.InputDocument(
                        id=doc.id, access_hash=doc.access_hash, file_reference=doc.file_reference
                    ),
                    emoji=emoji
                )
            )
        limit = 50 if (st.is_animated or st.is_video) else 120
        items = items[:limit]
        if not items:
            return await proc.edit("This sticker set has no cloneable stickers.")
        await client.invoke(
            raw.functions.stickers.CreateStickerSet(
                user_id=await client.resolve_peer(message.from_user.id),
                title=title,
                short_name=short,
                stickers=items,
                **_cs_kwargs(st.is_animated, st.is_video)
            )
        )
        await proc.edit(
            f"cloned {len(items)} stickers!",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("view pack", url=f"https://t.me/addstickers/{short}")]]),
        )
    except StickersetInvalid:
        with contextlib.suppress(Exception):
            await proc.edit("invalid sticker set")
    except Exception as e:
        with contextlib.suppress(Exception):
            await proc.edit(
                f"error: <code>{html.escape(str(e))}</code>",
                parse_mode=ParseMode.HTML,
            )
