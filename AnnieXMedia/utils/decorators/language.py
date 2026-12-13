# Authored By Certified Coders © 2025
import functools
import html
from pyrogram.enums import ParseMode
from pyrogram.types import LinkPreviewOptions
from AnnieXMedia import app
from config import SUPPORT_CHAT
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import get_lang, is_maintenance
from strings import get_string


def language(mystic):
    @functools.wraps(mystic)
    async def wrapper(_, message, **kwargs):
        if await is_maintenance() is False:
            if not message.from_user or message.from_user.id not in SUDOERS:
                return await message.reply_text(
                    text=f"{app.mention} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ, ᴠɪsɪᴛ <a href={html.escape(SUPPORT_CHAT)}>sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a> ғᴏʀ ᴋɴᴏᴡɪɴɢ ᴛʜᴇ ʀᴇᴀsᴏɴ.",
                    parse_mode=ParseMode.HTML,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
        try:
            await message.delete()
        except Exception:
            pass

        try:
            language = await get_lang(message.chat.id)
            language = get_string(language)
        except Exception:
            language = get_string("en")
        return await mystic(_, message, language)

    return wrapper


def languageCB(mystic):
    @functools.wraps(mystic)
    async def wrapper(_, CallbackQuery, **kwargs):
        if await is_maintenance() is False:
            if not CallbackQuery.from_user or CallbackQuery.from_user.id not in SUDOERS:
                bot_label = getattr(app, "name", None) or "Bot"
                return await CallbackQuery.answer(
                    f"{bot_label} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ, ᴠɪsɪᴛ sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ ғᴏʀ ᴋɴᴏᴡɪɴɢ ᴛʜᴇ ʀᴇᴀsᴏɴ.",
                    show_alert=True,
                )
        try:
            chat_id = (
                CallbackQuery.message.chat.id
                if CallbackQuery.message and CallbackQuery.message.chat
                else (CallbackQuery.from_user.id if CallbackQuery.from_user else 0)
            )
            language = await get_lang(chat_id)
            language = get_string(language)
        except Exception:
            language = get_string("en")
        return await mystic(_, CallbackQuery, language)

    return wrapper


def LanguageStart(mystic):
    @functools.wraps(mystic)
    async def wrapper(_, message, **kwargs):
        try:
            chat = getattr(message, "chat", None)
            if not chat and getattr(message, "message", None):
                chat = getattr(message.message, "chat", None)
            chat_id = chat.id if chat else (message.from_user.id if getattr(message, "from_user", None) else 0)
            language = await get_lang(chat_id)
            language = get_string(language)
        except Exception:
            language = get_string("en")
        return await mystic(_, message, language)

    return wrapper
