# Authored By Certified Coders © 2025
import html
import random
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS, SUPPORT_CHAT

def _support_url(raw: str) -> str:
    val = str(raw or "").strip()
    if val.startswith(("http://", "https://")):
        return val
    if val.startswith("@"):
        return f"https://t.me/{val.lstrip('@')}"
    return "https://t.me/Telegram"


BUTTON = InlineKeyboardMarkup([[InlineKeyboardButton("ꜱᴜᴘᴘᴏʀᴛ", url=_support_url(SUPPORT_CHAT))]])

MEDIA = {
    "cutie": "https://graph.org/file/24375c6e54609c0e4621c.mp4",
    "horny": "https://graph.org/file/eaa834a1cbfad29bd1fe4.mp4",
    "hot": "https://graph.org/file/745ba3ff07c1270958588.mp4",
    "sexy": "https://graph.org/file/58da22eb737af2f8963e6.mp4",
    "gay": "https://graph.org/file/850290f1f974c5421ce54.mp4",
    "lesbian": "https://graph.org/file/ff258085cf31f5385db8a.mp4",
    "boob": "https://i.gifer.com/8ZUg.gif",
    "cock": "https://telegra.ph/file/423414459345bf18310f5.gif",
}

TEMPLATES = {
    "cutie": "🍑 {mention} ɪꜱ {percent}% ᴄᴜᴛᴇ ʙᴀʙʏ🥀",
    "horny": "🔥 {mention} ɪꜱ {percent}% ʜᴏʀɴʏ!",
    "hot": "🔥 {mention} ɪꜱ {percent}% ʜᴏᴛ!",
    "sexy": "💋 {mention} ɪꜱ {percent}% ꜱᴇxʏ!",
    "gay": "🍷 {mention} ɪꜱ {percent}% ɢᴀʏ!",
    "lesbian": "💜 {mention} ɪꜱ {percent}% ʟᴇꜱʙɪᴀɴ!",
    "boob": "🍒 {mention}ꜱ ʙᴏᴏʙ ꜱɪᴢᴇ ɪꜱ {percent}!",
    "cock": "🍆 {mention} ᴄᴏᴄᴋ ꜱɪᴢᴇ ɪꜱ {percent}ᴄᴍ!",
}


def _replied_msg(message: Message) -> Message | None:
    rep = message.reply_to_message
    if rep and not getattr(rep, "forum_topic_created", None):
        return rep
    return None


def get_user_mention(message: Message) -> str:
    rep = _replied_msg(message)
    user = (rep.from_user if rep else None) or message.from_user
    if user:
        return f'<a href="tg://user?id={user.id}">{html.escape(user.first_name or "User")}</a>'
    sender_chat = (rep.sender_chat if rep else None) or message.sender_chat
    if sender_chat:
        return f'<a href="tg://user?id={sender_chat.id}">{html.escape(sender_chat.title or "Channel")}</a>'
    return "User"


def get_reply_id(message: Message) -> int | None:
    rep = _replied_msg(message)
    return rep.id if rep else None


@capture_err
async def handle_percentage_command(_, message: Message):
    command = message.command[0].lower()
    if command not in MEDIA or command not in TEMPLATES:
        return

    mention = get_user_mention(message)
    percent = random.randint(1, 100)
    text = TEMPLATES[command].format(mention=mention, percent=percent)
    media_url = MEDIA[command]

    try:
        await app.send_document(
            message.chat.id,
            media_url,
            caption=text,
            parse_mode=ParseMode.HTML,
            reply_markup=BUTTON,
            reply_to_message_id=get_reply_id(message),
        )
    except Exception:
        try:
            await app.send_message(
                message.chat.id,
                text,
                parse_mode=ParseMode.HTML,
                reply_markup=BUTTON,
                reply_to_message_id=get_reply_id(message),
            )
        except Exception:
            pass


for cmd in ["cutie", "horny", "hot", "sexy", "gay", "lesbian", "boob", "cock"]:
    app.on_message(filters.command(cmd) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)(handle_percentage_command)
