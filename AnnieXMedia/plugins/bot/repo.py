# Authored By Certified Coders © 2025
from pyrogram import filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS, BOT_USERNAME, OWNER_USERNAME, SUPPORT_CHANNEL, SUPPORT_CHAT, UPSTREAM_REPO

repo_caption = """**
🚀 ᴀᴍʀɪᴛ ᴍᴜsɪᴄ – ʀᴇᴘᴏsɪᴛᴏʀʏ 🚀

➤ ᴅᴇᴘʟᴏʏ ᴇᴀsɪʟʏ ᴏɴ ᴋᴏʏᴇʙ ғʀᴇᴇ / ᴠᴘs / ᴅᴏᴄᴋᴇʀ
➤ ʟᴀɢ ꜰʀᴇᴇ ᴍᴜsɪᴄ + ᴠɪᴅᴇᴏ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ sᴛʀᴇᴀᴍɪɴɢ
➤ ʜɪɢʜ sᴇᴄᴜʀɪᴛʏ & 24/7 sᴛᴀʙʟᴇ

ɪꜰ ʏᴏᴜ ꜰᴀᴄᴇ ᴀɴʏ ᴘʀᴏʙʟᴇᴍ, ᴊᴏɪɴ ᴏᴜʀ ꜱᴜᴘᴘᴏʀᴛ ɢʀᴏᴜᴘ
**"""


def _norm_tg_or_http(raw: str, fallback: str) -> str:
    val = str(raw or "").strip()
    if val.startswith(("http://", "https://")):
        return val
    if val.startswith("@"):
        return f"https://t.me/{val.lstrip('@')}"
    return fallback


@app.on_message(filters.command("repo") & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def show_repo(_, msg):
    owner_un = str(OWNER_USERNAME or "").lstrip("@")
    row2 = []
    if owner_un:
        row2.append(InlineKeyboardButton("👑 ᴏᴡɴᴇʀ", url=f"https://t.me/{owner_un}"))
    row2.append(InlineKeyboardButton("📢 ᴄʜᴀɴɴᴇʟ", url=_norm_tg_or_http(SUPPORT_CHANNEL, "https://t.me/Telegram")))
    row3 = [InlineKeyboardButton("🛠️ ꜱᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ", url=_norm_tg_or_http(SUPPORT_CHAT, "https://t.me/Telegram"))]
    if str(UPSTREAM_REPO or "").startswith(("http://", "https://")):
        row3.append(InlineKeyboardButton("🎵 ɢɪᴛʜᴜʙ", url=UPSTREAM_REPO))
    bot_u = (getattr(app, "username", None) or BOT_USERNAME or "").strip()
    buttons = []
    if bot_u:
        buttons.append([InlineKeyboardButton("➕ ᴀᴅᴅ ᴍᴇ ʙᴀʙʏ ✨", url=f"https://t.me/{bot_u}?startgroup=true")])
    buttons.extend([row2, row3])

    reply_markup = InlineKeyboardMarkup(buttons)

    try:  
        await msg.reply_photo(
            photo="https://telegra.ph/file/58afe55fee5ae99d6901b.jpg",
            caption=repo_caption,
            reply_markup=reply_markup
        )
    except Exception:
        try:
            await msg.reply_text(
                text=repo_caption,
                reply_markup=reply_markup
            )
        except Exception:
            pass
