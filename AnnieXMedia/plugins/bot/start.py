# Authored By Certified Coders © 2025
import asyncio
import html
import random
import time
from urllib.parse import quote
from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Message, WebAppInfo
from youtubesearchpython.aio import VideosSearch

import config
from AnnieXMedia import app
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.misc import _boot_
from AnnieXMedia.plugins.sudo.sudoers import sudoers_list
from AnnieXMedia.utils import bot_sys_stats
from AnnieXMedia.utils.database import (
    add_served_chat,
    add_served_user,
    blacklisted_chats,
    get_lang,
    get_served_chats_count,
    get_served_users_count,
    is_banned_user,
    is_gbanned_user,
    is_on_off,
)
from AnnieXMedia.utils.decorators.language import LanguageStart
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import get_readable_time
from AnnieXMedia.utils.inline.start import private_panel, start_panel
from AnnieXMedia.utils.inline.help import first_page
from config import BANNED_USERS, AYUV, HELP_IMG_URL, START_VIDS, STICKERS
from strings import get_string


async def delete_sticker_after_delay(message: Message, delay: int) -> None:
    await asyncio.sleep(delay)
    try:
        await message.delete()
    except Exception:
        pass


@app.on_message(filters.command(["start"]) & filters.private & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@LanguageStart
async def start_pm(client, message: Message, _):
    if message.from_user:
        if await is_banned_user(message.from_user.id) or await is_gbanned_user(message.from_user.id):
            return
        try:
            await add_served_user(message.from_user.id)
        except Exception:
            pass

    parts = (message.text or message.caption or "").split(None, 1)
    if len(parts) > 1:
        name = parts[1]
        has_https_webapp = str(config.WEBAPP_URL or "").startswith("https://")

        if name == "webapp":
            if not has_https_webapp:
                return await message.reply_text("ᴍɪɴɪ ᴀᴘᴘ ᴜʀʟ ɪs ɴᴏᴛ ᴄᴏɴғɪɢᴜʀᴇᴅ ᴏᴠᴇʀ ʜᴛᴛᴘs.")
            from AnnieXMedia.plugins.tools.webapp import build_private_webapp_markup
            return await message.reply_text(
                "🎵 <b>ᴀɴɴɪᴇxᴍᴜsɪᴄ ᴍɪɴɪ ᴀᴘᴘ</b>\n\nᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴏᴘᴇɴ ᴛʜᴇ ᴍᴜsɪᴄ ᴍɪɴɪ ᴀᴘᴘ &amp; ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ!",
                parse_mode=ParseMode.HTML,
                reply_markup=build_private_webapp_markup(),
            )

        if name == "game":
            if not has_https_webapp:
                return await message.reply_text("ᴍɪɴɪ ᴀᴘᴘ ᴜʀʟ ɪs ɴᴏᴛ ᴄᴏɴғɪɢᴜʀᴇᴅ ᴏᴠᴇʀ ʜᴛᴛᴘs.")
            from AnnieXMedia.plugins.tools.webapp import build_private_arcade_markup
            return await message.reply_text(
                "🕹️ <b>ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ (13 ɢᴀᴍᴇs)</b>\n\nᴄʜᴏᴏsᴇ ᴀ ɢᴀᴍᴇ ʙᴇʟᴏᴡ ᴛᴏ ᴘʟᴀʏ ᴀɴᴅ sᴇᴛ ʜɪɢʜ sᴄᴏʀᴇs!",
                parse_mode=ParseMode.HTML,
                reply_markup=build_private_arcade_markup(),
            )

        if name.startswith("game_"):
            if not has_https_webapp:
                return await message.reply_text("ᴍɪɴɪ ᴀᴘᴘ ᴜʀʟ ɪs ɴᴏᴛ ᴄᴏɴғɪɢᴜʀᴇᴅ ᴏᴠᴇʀ ʜᴛᴛᴘs.")
            from AnnieXMedia.core.webapp_api import GAME_LABELS
            from AnnieXMedia.plugins.tools.webapp import _GAME_KEY_ALIASES
            req_key = _GAME_KEY_ALIASES.get(name.split("_", 1)[1].lower(), "beats")
            label = html.escape(GAME_LABELS.get(req_key, "Neon Arcade"))
            return await message.reply_text(
                f"🕹️ <b>ʟᴀᴜɴᴄʜɪɴɢ {label}</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("▶ ᴘʟᴀʏ ɴᴏᴡ", web_app=WebAppInfo(url=f"{config.WEBAPP_URL}/game?game={req_key}"))]]
                ),
            )

        if name.startswith("play_"):
            vid = quote(name.split("_", 1)[1].strip()[:32], safe="-_")
            bot_u = getattr(app, "username", None) or config.BOT_USERNAME
            kb = (
                [[InlineKeyboardButton("🎵 ᴏᴘᴇɴ ᴍɪɴɪ ᴀᴘᴘ ᴛᴏ ᴘʟᴀʏ", web_app=WebAppInfo(url=f"{config.WEBAPP_URL}/app?tab=search"))]]
                if has_https_webapp
                else []
            )
            kb.append([InlineKeyboardButton("🎬 ᴡᴀᴛᴄʜ ᴏɴ ʏᴏᴜᴛᴜʙᴇ", url=f"https://www.youtube.com/watch?v={vid}")])
            return await message.reply_text(
                f"🎵 <b>ʀᴇᴀᴅʏ ᴛᴏ ᴘʟᴀʏ!</b>\n\n"
                f"• ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ǫᴜᴇᴜᴇ ɪɴ ʏᴏᴜʀ ɢʀᴏᴜᴘ ᴠᴄ ᴠɪᴀ ᴍɪɴɪ ᴀᴘᴘ, ᴏʀ ᴄᴏᴘʏ:\n"
                f"<code>/play https://www.youtube.com/watch?v={html.escape(vid)}</code>",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(kb),
            )

        if name.startswith("help"):
            keyboard = first_page(_)
            help_cap = _["help_1"].format(html.escape(config.SUPPORT_CHAT))
            try:
                return await message.reply_photo(
                    photo=HELP_IMG_URL,
                    caption=help_cap,
                    parse_mode=ParseMode.HTML,
                    reply_markup=keyboard,
                )
            except Exception:
                return await message.reply_text(
                    text=help_cap,
                    parse_mode=ParseMode.HTML,
                    reply_markup=keyboard,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )

        if name.startswith("sud"):
            await sudoers_list(client=client, message=message)
            if await is_on_off(2) and message.from_user:
                username = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "(none)"
                try:
                    await app.send_message(
                        chat_id=config.LOGGER_ID,
                        text=(
                            f"{message.from_user.mention} ᴊᴜsᴛ sᴛᴀʀᴛᴇᴅ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ᴄʜᴇᴄᴋ <b>sᴜᴅᴏʟɪsᴛ</b>.\n\n"
                            f"<b>ᴜsᴇʀ ɪᴅ :</b> <code>{message.from_user.id}</code>\n"
                            f"<b>ᴜsᴇʀɴᴀᴍᴇ :</b> {username}"
                        ),
                        parse_mode=ParseMode.HTML,
                    )
                except Exception:
                    pass
            return

        if name.startswith("inf"):
            m = await message.reply_text("🔎")
            try:
                vid_raw = name.replace("info_", "", 1) if name.startswith("info_") else name[3:]
                vid_id = quote(str(vid_raw)[:64], safe="-_")
                query = f"https://www.youtube.com/watch?v={vid_id}"
                results = VideosSearch(query, limit=1)
                data = await asyncio.wait_for(results.next(), timeout=10.0)
                res_list = (data or {}).get("result") or [] if isinstance(data, dict) else []
                result = res_list[0] if res_list and isinstance(res_list[0], dict) else None
                if not result:
                    await m.edit_text("No results found.")
                    return

                title = html.escape(str(result.get("title") or "Unknown")[:90])
                duration = html.escape(str(result.get("duration") or "Unknown"))
                views = html.escape(str((result.get("viewCount") or {}).get("short") or "Unknown"))
                thumbs = result.get("thumbnails") or [{}]
                thumb_cand = thumbs[0] if isinstance(thumbs, list) and thumbs and isinstance(thumbs[0], dict) else {}
                thumbnail = str(thumb_cand.get("url") or "").split("?")[0]
                channellink = (result.get("channel") or {}).get("link") or "https://youtube.com"
                channel = html.escape(str((result.get("channel") or {}).get("name") or "Unknown")[:60])
                link = result.get("link") or ""
                if not str(link).startswith(("http://", "https://")):
                    link = config.SUPPORT_CHAT
                published = html.escape(str(result.get("publishedTime") or "Unknown"))

                searched_text = _["start_6"].format(title, duration, views, published, html.escape(str(channellink)), channel, app.mention)
                key = InlineKeyboardMarkup(
                    [[InlineKeyboardButton(text=_["S_B_6"], url=link),
                      InlineKeyboardButton(text=_["S_B_4"], url=config.SUPPORT_CHAT)]]
                )

                try:
                    await app.send_photo(
                        chat_id=message.chat.id,
                        photo=thumbnail or HELP_IMG_URL,
                        caption=searched_text,
                        parse_mode=ParseMode.HTML,
                        reply_markup=key,
                    )
                except Exception:
                    await app.send_message(
                        chat_id=message.chat.id,
                        text=searched_text[:4096],
                        parse_mode=ParseMode.HTML,
                        reply_markup=key,
                        link_preview_options=LinkPreviewOptions(is_disabled=True),
                    )

                try:
                    await m.delete()
                except Exception:
                    pass

                if await is_on_off(2) and message.from_user:
                    username = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "(none)"
                    try:
                        await app.send_message(
                            chat_id=config.LOGGER_ID,
                            text=(
                                f"{message.from_user.mention} ᴊᴜsᴛ sᴛᴀʀᴛᴇᴅ ᴛʜᴇ ʙᴏᴛ ᴛᴏ ᴄʜᴇᴄᴋ <b>ᴛʀᴀᴄᴋ ɪɴғᴏʀᴍᴀᴛɪᴏɴ</b>.\n\n"
                                f"<b>ᴜsᴇʀ ɪᴅ :</b> <code>{message.from_user.id}</code>\n"
                                f"<b>ᴜsᴇʀɴᴀᴍᴇ :</b> {username}"
                            ),
                            parse_mode=ParseMode.HTML,
                        )
                    except Exception:
                        pass
            except Exception as e:
                err_txt = f"Error: {html.escape(str(e))}"
                try:
                    await m.edit_text(err_txt, parse_mode=ParseMode.HTML)
                except Exception:
                    await message.reply_text(err_txt, parse_mode=ParseMode.HTML)
            return

    out = private_panel(_)
    try:
        sticker_message = await message.reply_sticker(sticker=random.choice(STICKERS))
        spawn_task(delete_sticker_after_delay(sticker_message, 2), name="delete_start_sticker")
    except Exception:
        pass

    served_chats, served_users, (UP, CPU, RAM, DISK) = await asyncio.gather(
        get_served_chats_count(), get_served_users_count(), bot_sys_stats()
    )

    user_mention = message.from_user.mention if message.from_user else "User"
    caption_text = random.choice(AYUV).format(
        user_mention, app.mention, UP, DISK, CPU, RAM, served_users, served_chats
    )

    try:
        await message.reply_video(
            random.choice(START_VIDS),
            caption=caption_text,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(out),
        )
    except Exception:
        try:
            await message.reply_photo(
                photo=HELP_IMG_URL,
                caption=caption_text,
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(out),
            )
        except Exception:
            await message.reply_text(
                text=caption_text,
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(out),
            )

    if await is_on_off(2) and message.from_user:
        username = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "(none)"
        try:
            await app.send_message(
                chat_id=config.LOGGER_ID,
                text=(
                    f"{message.from_user.mention} ᴊᴜsᴛ sᴛᴀʀᴛᴇᴅ ᴛʜᴇ ʙᴏᴛ.\n\n"
                    f"<b>ᴜsᴇʀ ɪᴅ :</b> <code>{message.from_user.id}</code>\n"
                    f"<b>ᴜsᴇʀɴᴀᴍᴇ :</b> {username}"
                ),
                parse_mode=ParseMode.HTML,
            )
        except Exception:
            pass


@app.on_message(filters.command(["start"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@LanguageStart
async def start_gp(client, message: Message, _):
    out = start_panel(_)
    uptime = int(time.time() - _boot_)
    try:
        await message.reply_video(
            random.choice(START_VIDS),
            caption=_["start_1"].format(app.mention, get_readable_time(uptime)),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(out),
        )
    except Exception:
        try:
            await message.reply_text(
                _["start_1"].format(app.mention, get_readable_time(uptime)),
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(out),
            )
        except Exception:
            pass
    return await add_served_chat(message.chat.id)


@app.on_message(filters.new_chat_members, group=-1)
@capture_err
async def welcome(client, message: Message):
    language = await get_lang(message.chat.id)
    _ = get_string(language)
    for member in message.new_chat_members:
        try:
            if member.id in BANNED_USERS or await is_banned_user(member.id) or await is_gbanned_user(member.id):
                try:
                    await message.chat.ban_member(member.id)
                except Exception:
                    pass

            if member.id == app.id:
                if message.chat.type not in (ChatType.SUPERGROUP, ChatType.FORUM):
                    await message.reply_text(_["start_4"], parse_mode=ParseMode.HTML)
                    return await app.leave_chat(message.chat.id)

                if message.chat.id in await blacklisted_chats():
                    bot_u = (getattr(app, "username", None) or config.BOT_USERNAME or "").lstrip("@")
                    sudo_link = f"https://t.me/{bot_u}?start=sudolist" if bot_u else html.escape(config.SUPPORT_CHAT)
                    await message.reply_text(
                        _["start_5"].format(
                            app.mention,
                            sudo_link,
                            html.escape(config.SUPPORT_CHAT),
                        ),
                        parse_mode=ParseMode.HTML,
                        link_preview_options=LinkPreviewOptions(is_disabled=True),
                    )
                    return await app.leave_chat(message.chat.id)

                user_mention = message.from_user.mention if message.from_user else "User"
                out = start_panel(_)
                welcome_caption = _["start_3"].format(
                    user_mention,
                    app.mention,
                    html.escape((message.chat.title or "Group")[:80]),
                    app.mention,
                )
                try:
                    await message.reply_video(
                        random.choice(START_VIDS),
                        caption=welcome_caption,
                        parse_mode=ParseMode.HTML,
                        reply_markup=InlineKeyboardMarkup(out),
                    )
                except Exception:
                    try:
                        await message.reply_text(
                            welcome_caption[:4096],
                            parse_mode=ParseMode.HTML,
                            reply_markup=InlineKeyboardMarkup(out),
                        )
                    except Exception:
                        pass
                await add_served_chat(message.chat.id)
            elif not getattr(member, "is_bot", False):
                from AnnieXMedia.core.party_sync import trigger_welcome_shoutout

                spawn_task(
                    trigger_welcome_shoutout(message.chat.id, getattr(member, "first_name", "Friend")),
                    name=f"welsong_{message.chat.id}",
                )

        except Exception as ex:
            LOGGER(__name__).debug(f"welcome error: {ex}")
