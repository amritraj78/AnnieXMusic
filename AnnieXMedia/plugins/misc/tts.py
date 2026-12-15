# Authored By Certified Coders © 2025
import asyncio
import html
import os
import tempfile
import time
from collections import OrderedDict
from math import ceil
from typing import Dict, List, Tuple

from pyrogram import Client, filters
from pyrogram.enums import ChatAction, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS

_voice_sessions: OrderedDict[Tuple[int, int], Tuple[str, float]] = OrderedDict()
_MAX_VOICE_SESSIONS = 2000
_SESSION_TTL = 900.0
_MAX_TTS_CHARS = 1500
_voices: List[dict] = []
_languages: List[str] = []
_VOICES_LOCK = asyncio.Lock()

PER_ROW = 4
PER_PAGE = 16


async def _init_voices() -> bool:
    global _voices, _languages
    if _voices:
        return True

    async with _VOICES_LOCK:
        if _voices:
            return True
        try:
            import edge_tts

            raw = await asyncio.wait_for(edge_tts.list_voices(), timeout=8.0)
            _voices = [
                {
                    "short_name": v["ShortName"],
                    "locale": v["Locale"],
                    "gender": v["Gender"],
                }
                for v in raw
            ]
            _languages = sorted({v["locale"].split("-", 1)[0] for v in _voices})
            return bool(_voices)
        except Exception as e:
            LOGGER(__name__).warning("edge_tts.list_voices failed: %s", e)
            return False


def _paginate(items: List[str], page: int) -> Tuple[List[str], int, int]:
    total = len(items)
    pages = max(1, ceil(total / PER_PAGE))
    page = max(1, min(page, pages))
    start = (page - 1) * PER_PAGE
    return items[start : start + PER_PAGE], pages, start


def _build_keyboard(
    items: List[str],
    step: str,
    extra: Dict[str, str],
    page: int,
) -> InlineKeyboardMarkup:
    if not items:
        return InlineKeyboardMarkup([])

    page_items, total_pages, start_idx = _paginate(items, page)
    row_width = 2 if step == "model" else PER_ROW

    rows: List[List[InlineKeyboardButton]] = []
    for i in range(0, len(page_items), row_width):
        chunk = page_items[i : i + row_width]
        rows.append(
            [
                InlineKeyboardButton(
                    text=item,
                    callback_data="tts:"
                    + f"s={step}"
                    + "".join(f"|{k}={v}" for k, v in extra.items())
                    + f"|p={page}|i={start_idx + i + offset}",
                )
                for offset, item in enumerate(chunk)
            ]
        )

    nav: List[InlineKeyboardButton] = []
    if page > 1:
        nav.append(
            InlineKeyboardButton(
                "◀️ Prev",
                callback_data="tts:"
                + f"s={step}"
                + "".join(f"|{k}={v}" for k, v in extra.items())
                + f"|p={page-1}",
            )
        )
    if page < total_pages:
        nav.append(
            InlineKeyboardButton(
                "Next ▶️",
                callback_data="tts:"
                + f"s={step}"
                + "".join(f"|{k}={v}" for k, v in extra.items())
                + f"|p={page+1}",
            )
        )
    if nav:
        rows.append(nav)

    return InlineKeyboardMarkup(rows)


def _session_key(chat_id: int, user_id: int) -> Tuple[int, int]:
    return chat_id, user_id


def _put_voice_session(key: Tuple[int, int], text: str) -> None:
    now = time.monotonic()
    while _voice_sessions:
        _, (_, ts) = next(iter(_voice_sessions.items()))
        if now - ts > _SESSION_TTL or len(_voice_sessions) >= _MAX_VOICE_SESSIONS:
            _voice_sessions.popitem(last=False)
        else:
            break
    _voice_sessions[key] = (text, now)
    _voice_sessions.move_to_end(key)


def _get_voice_session(key: Tuple[int, int]) -> str | None:
    entry = _voice_sessions.get(key)
    if not entry:
        return None
    text, ts = entry
    if time.monotonic() - ts > _SESSION_TTL:
        _voice_sessions.pop(key, None)
        return None
    return text


def _cleanup(path: str) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


async def _synthesize(voice: str, text: str, out_path: str) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice)
    await asyncio.wait_for(comm.save(out_path), timeout=30.0)


@app.on_message(filters.command("voices") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_voices(client: Client, message: Message):
    parts = (message.text or message.caption or "").split(None, 1)
    if len(parts) < 2 or not parts[1].strip():
        return await message.reply_text(
            "❌ Please provide the text to convert.\n\nExample: <code>/voices Hello world</code>",
            parse_mode=ParseMode.HTML,
        )

    if not message.from_user:
        return await message.reply_text("❌ Please run this command as a standard user.")

    text = parts[1].strip()
    if len(text) > _MAX_TTS_CHARS:
        return await message.reply_text(f"❌ Text too long (max {_MAX_TTS_CHARS} characters).")

    if not await _init_voices():
        return await message.reply_text("⚠️ Voice list is temporarily unavailable. Try again shortly.")

    _put_voice_session(_session_key(message.chat.id, message.from_user.id), text)

    kb = _build_keyboard(_languages, step="lang", extra={}, page=1)
    await message.reply_text(
        "🌐 <b>Step 1:</b> Select a language",
        reply_markup=kb,
        parse_mode=ParseMode.HTML,
    )


@app.on_message(filters.command("tts") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_tts(client: Client, message: Message):
    parts = (message.text or message.caption or "").split(None, 2)
    if len(parts) < 3 or not parts[2].strip():
        return await message.reply_text(
            "❌ Usage:\n<code>/tts &lt;voice_model&gt; &lt;text&gt;</code>\nAlternatively try /voices for guided selection.",
            parse_mode=ParseMode.HTML,
        )

    if not await _init_voices():
        return await message.reply_text("⚠️ Voice list is temporarily unavailable. Try again shortly.")

    voice = parts[1].strip()
    text = parts[2].strip()
    if len(text) > _MAX_TTS_CHARS:
        return await message.reply_text(f"❌ Text too long (max {_MAX_TTS_CHARS} characters).")

    if not any(v["short_name"] == voice for v in _voices):
        safe_voice = html.escape(voice)
        return await message.reply_text(
            f"⚠️ Unknown voice: <code>{safe_voice}</code>\nUse /voiceall or /voices to browse voices.",
            parse_mode=ParseMode.HTML,
        )

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp_file:
        tmp = tmp_file.name

    try:
        await client.send_chat_action(message.chat.id, ChatAction.RECORD_AUDIO)
        await _synthesize(voice, text, tmp)

        await client.send_chat_action(message.chat.id, ChatAction.UPLOAD_AUDIO)
        await client.send_audio(
            chat_id=message.chat.id,
            audio=tmp,
            caption=f"🗣️ <code>{html.escape(voice)}</code>",
            reply_to_message_id=message.id,
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        safe_err = html.escape(redact_secrets(str(exc)))
        await message.reply_text(f"⚠️ Failed to generate speech: <code>{safe_err}</code>", parse_mode=ParseMode.HTML)
    finally:
        await asyncio.to_thread(_cleanup, tmp)


def _regions_for_lang(lang: str) -> List[str]:
    return sorted(
        {
            v["locale"].split("-", 1)[1]
            for v in _voices
            if v["locale"].startswith(f"{lang}-") and "-" in v["locale"]
        }
    )


def _models_for_locale(lang: str, region: str) -> List[str]:
    locale = f"{lang}-{region}"
    return sorted([v["short_name"] for v in _voices if v["locale"] == locale])


@app.on_callback_query(filters.regex(r"^tts:") & ~BANNED_USERS)
@capture_callback_err
async def cb_tts(client: Client, callback: CallbackQuery):
    if not callback.from_user:
        return await callback.answer("❌ User not found.", show_alert=True)
    if not callback.message:
        return await callback.answer()

    data = callback.data[4:]
    parts = dict(p.split("=", 1) for p in data.split("|") if "=" in p)
    step = parts.get("s")
    try:
        page = max(1, int(parts.get("p", "1")))
    except ValueError:
        return await callback.answer("⚠️ Invalid callback data.", show_alert=True)

    key = _session_key(callback.message.chat.id, callback.from_user.id)
    text = _get_voice_session(key)
    if not text:
        return await callback.answer(
            "⚠️ Session expired. Send /voices again.", show_alert=True
        )

    if not await _init_voices():
        return await callback.answer("⚠️ Voices temporarily unavailable.", show_alert=True)

    if step == "lang":
        if "i" not in parts:
            kb = _build_keyboard(_languages, "lang", {}, page)
            await callback.answer()
            return await callback.edit_message_text(
                "🌐 <b>Step 1:</b> Select a language",
                reply_markup=kb,
                parse_mode=ParseMode.HTML,
            )

        try:
            idx = int(parts["i"])
            lang = _languages[idx]
        except (ValueError, IndexError):
            return await callback.answer("⚠️ Selection expired.", show_alert=True)

        regions = _regions_for_lang(lang)
        kb = _build_keyboard(regions, "region", {"l": lang}, 1)
        await callback.answer()
        return await callback.edit_message_text(
            "🌍 <b>Step 2:</b> Select a region",
            reply_markup=kb,
            parse_mode=ParseMode.HTML,
        )

    if step == "region":
        lang = parts.get("l")
        if not lang:
            return await callback.answer("⚠️ Session data incomplete.", show_alert=True)
        regions = _regions_for_lang(lang)

        if "i" not in parts:
            kb = _build_keyboard(regions, "region", {"l": lang}, page)
            await callback.answer()
            return await callback.edit_message_text(
                "🌍 <b>Step 2:</b> Select a region",
                reply_markup=kb,
                parse_mode=ParseMode.HTML,
            )

        try:
            idx = int(parts["i"])
            region = regions[idx]
        except (ValueError, IndexError):
            return await callback.answer("⚠️ Selection expired.", show_alert=True)

        models = _models_for_locale(lang, region)
        kb = _build_keyboard(models, "model", {"l": lang, "r": region}, 1)
        await callback.answer()
        return await callback.edit_message_text(
            "🔊 <b>Step 3:</b> Choose a voice model",
            reply_markup=kb,
            parse_mode=ParseMode.HTML,
        )

    if step == "model":
        lang = parts.get("l")
        region = parts.get("r")
        if not lang or not region:
            return await callback.answer("⚠️ Session data incomplete.", show_alert=True)
        models = _models_for_locale(lang, region)

        if "i" not in parts:
            kb = _build_keyboard(models, "model", {"l": lang, "r": region}, page)
            await callback.answer()
            return await callback.edit_message_text(
                "🔊 <b>Step 3:</b> Choose a voice model",
                reply_markup=kb,
                parse_mode=ParseMode.HTML,
            )

        try:
            idx = int(parts["i"])
            voice = models[idx]
        except (ValueError, IndexError):
            return await callback.answer("⚠️ Selection expired.", show_alert=True)

        # Pop immediately so duplicate clicks cannot double-synthesize the same session.
        _voice_sessions.pop(key, None)
        await callback.answer("🔊 Synthesizing audio...")
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp_file:
            tmp = tmp_file.name

        reply_msg = callback.message.reply_to_message
        if reply_msg and getattr(reply_msg, "forum_topic_created", None):
            reply_msg = None

        try:
            await client.send_chat_action(callback.message.chat.id, ChatAction.RECORD_AUDIO)
            await _synthesize(voice, text, tmp)

            await client.send_chat_action(callback.message.chat.id, ChatAction.UPLOAD_AUDIO)
            await client.send_audio(
                chat_id=callback.message.chat.id,
                audio=tmp,
                caption=f"🗣️ <code>{html.escape(voice)}</code>",
                reply_to_message_id=reply_msg.id if reply_msg else callback.message.id,
                parse_mode=ParseMode.HTML,
            )
            await callback.edit_message_text("✅ Audio generated successfully!")
        except Exception as exc:
            safe_err = html.escape(redact_secrets(str(exc)))
            await callback.message.reply_text(
                f"⚠️ Generation failed: <code>{safe_err}</code>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            await asyncio.to_thread(_cleanup, tmp)
        return

    await callback.answer("🤔 Unknown action. Send /voices again.", show_alert=True)


@app.on_message(filters.command("voiceall") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_voiceall(client: Client, message: Message):
    if not await _init_voices() or not _voices:
        return await message.reply_text("⚠️ Voice list is temporarily unavailable. Try again shortly.")

    sorted_voices = sorted(_voices, key=lambda v: v["short_name"])
    lines = [
        f"{v['short_name']} — {v['locale']} ({v['gender']})" for v in sorted_voices
    ]

    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tmp_file:
        path = tmp_file.name
        tmp_file.write("\n".join(lines).encode("utf-8"))

    try:
        await message.reply_document(document=path, caption="📋 List of all available voices")
    finally:
        await asyncio.to_thread(_cleanup, path)
