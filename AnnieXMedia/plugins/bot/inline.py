# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram.enums import ParseMode
from pyrogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultArticle,
    InlineQueryResultPhoto,
    InputTextMessageContent,
)
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia.utils.inlinequery import answer
import config
from config import BANNED_USERS
from AnnieXMedia import app


@app.on_inline_query(~BANNED_USERS)
async def inline_query_handler(client, query):
    text = query.query.strip().lower()
    answers = []
    if text.strip() == "":
        try:
            await client.answer_inline_query(query.id, results=answer, cache_time=10)
        except Exception:
            return
    elif text == "challenge" or text.startswith("challenge "):
        from AnnieXMedia.core.webapp_api import GAME_LABELS
        from AnnieXMedia.plugins.tools.webapp import _GAME_KEY_ALIASES

        arg = text.split(None, 1)[1].strip() if " " in text else "beats"
        g_key = _GAME_KEY_ALIASES.get(arg, "beats")
        raw_lbl = GAME_LABELS.get(g_key, "Beat Tiles")
        g_lbl = html.escape(raw_lbl)
        bot_u = (getattr(app, "username", None) or config.BOT_USERNAME or "").strip()
        rm = (
            InlineKeyboardMarkup(
                [[InlineKeyboardButton(f"🕹️ ᴘʟᴀʏ {raw_lbl}", url=f"https://t.me/{bot_u}?start=game_{g_key}")]]
            )
            if bot_u
            else None
        )
        art = InlineQueryResultArticle(
            id=f"chg_{g_key}",
            title=f"⚔️ Challenge: {raw_lbl}",
            description="Send an interactive Neon Arcade battle invite!",
            input_message_content=InputTextMessageContent(
                f"⚔️ <b>ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ ᴄʜᴀʟʟᴇɴɢᴇ!</b>\n\n• <b>ɢᴀᴍᴇ :</b> <code>{g_lbl}</code>\nᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴀᴄᴄᴇᴘᴛ &amp; ꜱᴇᴛ ᴀ ɴᴇᴡ #1 ꜱᴄᴏʀᴇ!",
                parse_mode=ParseMode.HTML,
            ),
            reply_markup=rm,
        )
        try:
            return await client.answer_inline_query(query.id, results=[art], cache_time=15)
        except Exception:
            return
    elif text == "radio" or text.startswith("radio "):
        from AnnieXMedia.plugins.play.radio import _STATIONS

        bot_u = (getattr(app, "username", None) or config.BOT_USERNAME or "").strip()
        rm_rad = (
            InlineKeyboardMarkup(
                [[InlineKeyboardButton("🎵 ᴏᴘᴇɴ ᴍɪɴɪ ᴀᴘᴘ", url=f"https://t.me/{bot_u}?start=webapp")]]
            )
            if bot_u
            else None
        )
        arts = []
        for skey, sdata in _STATIONS.items():
            arts.append(
                InlineQueryResultArticle(
                    id=f"rad_{skey}",
                    title=sdata["label"],
                    description=f"Share Vibe Radio ({skey})",
                    input_message_content=InputTextMessageContent(
                        f"📻 <b>{sdata['label']}</b>\n\n<i>ʀᴜɴ <code>/radio {skey}</code> ɪɴ ᴀɴʏ ɢʀᴏᴜᴘ ᴠᴄ ᴛᴏ sᴛᴀʀᴛ ᴛʜɪs ᴠɪʙᴇ!</i>",
                        parse_mode=ParseMode.HTML,
                    ),
                    reply_markup=rm_rad,
                )
            )
        try:
            return await client.answer_inline_query(query.id, results=arts, cache_time=30)
        except Exception:
            return
    else:
        try:
            a = VideosSearch(text, limit=15)
            data = await asyncio.wait_for(a.next(), timeout=10.0)
            result = (data or {}).get("result", []) if isinstance(data, dict) else []
        except Exception:
            result = []

        if not result:
            try:
                await client.answer_inline_query(query.id, results=[], cache_time=5)
            except Exception:
                pass
            return

        for x in range(min(15, len(result))):
            item = result[x]
            if not isinstance(item, dict):
                continue
            title = (item.get("title") or "Unknown").title()[:120]
            duration = item.get("duration") or "Unknown"
            views_obj = item.get("viewCount")
            views = views_obj.get("short", "Unknown") if isinstance(views_obj, dict) else "Unknown"
            thumbs = item.get("thumbnails") or [{}]
            first_thumb = thumbs[0] if isinstance(thumbs, list) and thumbs and isinstance(thumbs[0], dict) else {}
            thumbnail = str(first_thumb.get("url") or "").split("?")[0] or "https://telegra.ph/file/58afe55fee5ae99d6901b.jpg"
            channel_info = item.get("channel")
            if not isinstance(channel_info, dict):
                channel_info = {}
            channellink = str(channel_info.get("link") or "https://youtube.com")
            if not channellink.startswith(("http://", "https://")):
                channellink = "https://youtube.com"
            channel = str(channel_info.get("name") or "YouTube")[:80]
            link = str(item.get("link") or "https://youtube.com")
            if not link.startswith(("http://", "https://")):
                link = "https://youtube.com"
            if not thumbnail.startswith(("http://", "https://")):
                thumbnail = "https://telegra.ph/file/58afe55fee5ae99d6901b.jpg"
            published = item.get("publishedTime") or "Unknown"
            description = f"{views} | {duration} ᴍɪɴᴜᴛᴇs | {channel}  | {published}"
            bot_u = (getattr(app, "username", None) or config.BOT_USERNAME or "").strip()
            vid = str(item.get("id") or "")
            row_btns = [InlineKeyboardButton(text="ʏᴏᴜᴛᴜʙᴇ 🎄", url=link)]
            if vid and bot_u:
                row_btns.insert(0, InlineKeyboardButton(text="▶ ᴘʟᴀʏ ɪɴ ʙᴏᴛ", url=f"https://t.me/{bot_u}?start=play_{vid}"))
            buttons = InlineKeyboardMarkup([row_btns])
            app_name = html.escape(getattr(app, "name", None) or "AnnieXMusic")
            searched_text = (
                f"\n❄ <b>ᴛɪᴛʟᴇ :</b> <a href=\"{html.escape(link)}\">{html.escape(title)}</a>\n\n"
                f"⏳ <b>ᴅᴜʀᴀᴛɪᴏɴ :</b> {html.escape(str(duration))} ᴍɪɴᴜᴛᴇs\n"
                f"👀 <b>ᴠɪᴇᴡs :</b> <code>{html.escape(str(views))}</code>\n"
                f"🎥 <b>ᴄʜᴀɴɴᴇʟ :</b> <a href=\"{html.escape(channellink)}\">{html.escape(channel)}</a>\n"
                f"⏰ <b>ᴘᴜʙʟɪsʜᴇᴅ ᴏɴ :</b> {html.escape(str(published))}\n\n\n"
                f"<u><b>➻ ɪɴʟɪɴᴇ sᴇᴀʀᴄʜ ᴍᴏᴅᴇ ʙʏ {app_name}</b></u>"
            )[:1024]
            answers.append(
                InlineQueryResultPhoto(
                    photo_url=thumbnail,
                    title=title,
                    thumb_url=thumbnail,
                    description=description,
                    caption=searched_text,
                    parse_mode=ParseMode.HTML,
                    reply_markup=buttons,
                )
            )
        try:
            return await client.answer_inline_query(query.id, results=answers)
        except Exception:
            return
