# Authored By Certified Coders © 2025
import html
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message
from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

_translator = None


def _get_translator():
    global _translator
    if _translator is None:
        from gpytranslate import Translator

        _translator = Translator()
    return _translator


@app.on_message(filters.command("tr") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def translate(_, message: Message):
    reply = message.reply_to_message
    if reply and getattr(reply, "forum_topic_created", None):
        reply = None

    if not reply or not (reply.text or reply.caption):
        return await message.reply_text("📌 ʀᴇᴘʟʏ ᴛᴏ ᴀ ᴛᴇxᴛ ᴏʀ ᴄᴀᴘᴛɪᴏɴ ᴛᴏ ᴛʀᴀɴsʟᴀᴛᴇ.")

    content = (reply.text or reply.caption)[:4000]

    try:
        translator = _get_translator()
        if len(message.command) > 1 and (message.text or message.caption):
            arg = (message.text or message.caption or "").split(maxsplit=1)[1].strip().lower()
            if "//" in arg:
                src_part, dst_part = arg.split("//", 1)
                source_lang = src_part.strip()
                target_lang = dst_part.strip() or "en"
                if not source_lang:
                    source_lang = await translator.detect(content)
            else:
                source_lang = await translator.detect(content)
                target_lang = arg or "en"
        else:
            source_lang = await translator.detect(content)
            target_lang = "en"

        result = await translator(content, sourcelang=source_lang, targetlang=target_lang)
        translated = (getattr(result, "text", None) or "").strip()
        if not translated:
            return await message.reply_text("<b>❌ ᴛʀᴀɴsʟᴀᴛɪᴏɴ ʀᴇᴛᴜʀɴᴇᴅ ᴇᴍᴘᴛʏ ᴛᴇxᴛ.</b>", parse_mode=ParseMode.HTML)

        safe_src = html.escape(str(source_lang)[:32])
        safe_dst = html.escape(str(target_lang)[:32])
        safe_txt = html.escape(translated[:3500])
        await message.reply_text(
            f"🌐 <b>ᴛʀᴀɴsʟᴀᴛᴇᴅ:</b> <code>{safe_src}</code> ➜ <code>{safe_dst}</code>\n\n"
            f"<code>{safe_txt}</code>",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        safe_err = html.escape(str(e)[:500])
        await message.reply_text(
            f"❌ <b>ᴛʀᴀɴsʟᴀᴛɪᴏɴ ꜰᴀɪʟᴇᴅ:</b> <code>{safe_err}</code>",
            parse_mode=ParseMode.HTML,
        )
