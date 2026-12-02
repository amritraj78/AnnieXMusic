# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram.enums import ParseMode
from pyrogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultPhoto,
)
from youtubesearchpython.aio import VideosSearch

from AnnieXMedia.utils.inlinequery import answer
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
    else:
        try:
            a = VideosSearch(text, limit=20)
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
            title = (item.get("title") or "Unknown").title()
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
            channel = channel_info.get("name") or "YouTube"
            link = str(item.get("link") or "https://youtube.com")
            if not link.startswith(("http://", "https://")):
                link = "https://youtube.com"
            if not thumbnail.startswith(("http://", "https://")):
                thumbnail = "https://telegra.ph/file/58afe55fee5ae99d6901b.jpg"
            published = item.get("publishedTime") or "Unknown"
            description = f"{views} | {duration} ᴍɪɴᴜᴛᴇs | {channel}  | {published}"
            buttons = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text="ʏᴏᴜᴛᴜʙᴇ 🎄",
                            url=link,
                        )
                    ],
                ]
            )
            searched_text = f"""
❄ <b>ᴛɪᴛʟᴇ :</b> <a href="{html.escape(link)}">{html.escape(title)}</a>

⏳ <b>ᴅᴜʀᴀᴛɪᴏɴ :</b> {html.escape(str(duration))} ᴍɪɴᴜᴛᴇs
👀 <b>ᴠɪᴇᴡs :</b> <code>{html.escape(str(views))}</code>
🎥 <b>ᴄʜᴀɴɴᴇʟ :</b> <a href="{html.escape(channellink)}">{html.escape(channel)}</a>
⏰ <b>ᴘᴜʙʟɪsʜᴇᴅ ᴏɴ :</b> {html.escape(str(published))}


<u><b>➻ ɪɴʟɪɴᴇ sᴇᴀʀᴄʜ ᴍᴏᴅᴇ ʙʏ {html.escape(app.name or 'AnnieXMusic')}</b></u>"""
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
