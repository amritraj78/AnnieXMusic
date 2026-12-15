# Authored By Certified Coders © 2025
"""Telegram Mini App, Neon Arcade Games, and BotFather Game callback handlers."""
import contextlib
import html

from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)

import config
from AnnieXMedia import app
from AnnieXMedia.core.webapp_api import GAME_LABELS
from AnnieXMedia.core.webapp_auth import set_webapp_menu_button, sign_game_launch
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS

log = LOGGER(__name__)

_WEBAPP_URL = config.WEBAPP_URL
_GAME_NAME = config.GAME_SHORT_NAME

_GAME_KEY_ALIASES = {
    "snake": "snake",
    "flappy": "flappy",
    "beats": "beats",
    "tiles": "beats",
    "breaker": "breaker",
    "brick": "breaker",
    "bricks": "breaker",
    "breakout": "breaker",
    "2048": "g2048",
    "g2048": "g2048",
    "memory": "memory",
    "simon": "memory",
    "mem": "memory",
    "tictactoe": "tictactoe",
    "tictac": "tictactoe",
    "ttt": "tictactoe",
    "xo": "tictactoe",
    "tic": "tictactoe",
    "ludo": "ludo",
    "chess": "chess",
    "satranj": "chess",
    "shooter": "shooter",
    "space": "shooter",
    "invaders": "shooter",
    "tetris": "tetris",
    "blocks": "tetris",
    "stack": "stack",
    "tower": "stack",
    "wordle": "wordle",
    "words": "wordle",
}


def build_private_webapp_markup() -> InlineKeyboardMarkup:
    """Return private-chat WebApp buttons (Telegram only allows web_app buttons in private chats)."""
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🎵 ᴍᴜsɪᴄ ᴍɪɴɪ ᴀᴘᴘ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/app"))],
            [
                InlineKeyboardButton("🔍 ꜱᴇᴀʀᴄʜ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/app?tab=search")),
                InlineKeyboardButton("🕹️ ᴀʀᴄᴀᴅᴇ (13)", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game")),
            ],
        ]
    )


def build_private_arcade_markup() -> InlineKeyboardMarkup:
    """Return private-chat WebApp buttons for all 13 Neon Arcade games."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎹 ʙᴇᴀᴛs", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=beats")),
                InlineKeyboardButton("🐍 sɴᴀᴋᴇ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=snake")),
                InlineKeyboardButton("⚡ ғʟᴀᴘᴘʏ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=flappy")),
            ],
            [
                InlineKeyboardButton("🧱 ʙʀᴇᴀᴋᴇʀ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=breaker")),
                InlineKeyboardButton("🔢 2048", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=g2048")),
                InlineKeyboardButton("🧠 ᴍᴇᴍᴏʀʏ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=memory")),
            ],
            [
                InlineKeyboardButton("⭕ ᴛᴛᴛ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=tictactoe")),
                InlineKeyboardButton("🎲 ʟᴜᴅᴏ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=ludo")),
                InlineKeyboardButton("♟️ ᴄʜᴇss", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=chess")),
            ],
            [
                InlineKeyboardButton("👾 sʜᴏᴏᴛᴇʀ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=shooter")),
                InlineKeyboardButton("🧩 ᴛᴇᴛʀɪs", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=tetris")),
                InlineKeyboardButton("🌀 sᴛᴀᴄᴋ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=stack")),
            ],
            [
                InlineKeyboardButton("🔤 ᴡᴏʀᴅʟᴇ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game=wordle")),
                InlineKeyboardButton("🎵 ᴍᴜsɪᴄ ᴀᴘᴘ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/app")),
            ],
        ]
    )


def _bot_username() -> str:
    return str(getattr(app, "username", None) or config.BOT_USERNAME or "").lstrip("@")


@app.on_message(filters.command(["app", "webapp", "miniapp"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_app(_, message: Message):
    """Open the AnnieXMusic Mini App cleanly in both private and group chats."""
    if message.chat.type == ChatType.PRIVATE:
        if not _WEBAPP_URL.startswith("https://"):
            return await message.reply_text(
                "⚠️ ᴍᴜsɪᴄ ᴍɪɴɪ ᴀᴘᴘ ᴜʀʟ ɪs ɴᴏᴛ ᴄᴏɴғɪɢᴜʀᴇᴅ ᴡɪᴛʜ ʜᴛᴛᴘs ʏᴇᴛ.",
                parse_mode=ParseMode.HTML,
            )
        return await message.reply_text(
            "🎵 <b>ᴀɴɴɪᴇxᴍᴜsɪᴄ ᴍɪɴɪ ᴀᴘᴘ</b>\n\n"
            "• ʟɪᴠᴇ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ ᴘʟᴀʏᴇʀ &amp; ǫᴜᴇᴜᴇ ᴄᴏɴᴛʀᴏʟs\n"
            "• ɪɴsᴛᴀɴᴛ sᴏɴɢ sᴇᴀʀᴄʜ &amp; ǫᴜᴇᴜᴇ ɪɴᴛᴏ ɢʀᴏᴜᴘ ᴠᴄ\n"
            "• ʙᴜɪʟᴛ-ɪɴ 13-ɪɴ-1 ᴠᴇʟᴠᴇᴛ ᴀᴜʀᴏʀᴀ ᴀʀᴄᴀᴅᴇ &amp; ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅs",
            parse_mode=ParseMode.HTML,
            reply_markup=build_private_webapp_markup(),
        )

    bot_user = _bot_username()
    return await message.reply_text(
        "🎵 <b>ᴀɴɴɪᴇxᴍᴜsɪᴄ ᴍɪɴɪ ᴀᴘᴘ</b>\n\n"
        "ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ʟᴀᴜɴᴄʜ ᴛʜᴇ ᴡᴇʙ ᴀᴘᴘ ᴅɪʀᴇᴄᴛʟʏ ᴡɪᴛʜ ᴛʜɪs ᴄʜᴀᴛ ᴄᴏɴɴᴇᴄᴛᴇᴅ!",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🎵 ᴏᴘᴇɴ ᴍᴜsɪᴄ ᴍɪɴɪ ᴀᴘᴘ", url=f"https://t.me/{bot_user}?start=webapp")]]
        ),
    )


@app.on_message(
    filters.command(["game", "arcade", "chess", "ludo", "ttt", "tictactoe", "shooter", "tetris", "stack", "wordle"])
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cmd_game(_, message: Message):
    """Launch BotFather native game (if configured) or Neon Arcade Web App."""
    cmd = message.command[0].lower() if message.command else "game"
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    target_game = _GAME_KEY_ALIASES.get(arg) or (_GAME_KEY_ALIASES.get(cmd) if cmd not in ("game", "arcade") else "") or ""

    # Try BotFather /newgame card when `/game` is called without a specific sub-game
    if cmd == "game" and not target_game and _GAME_NAME:
        with contextlib.suppress(Exception):
            await app.send_game(message.chat.id, _GAME_NAME)
            return

    if message.chat.type == ChatType.PRIVATE:
        if not _WEBAPP_URL.startswith("https://"):
            return await message.reply_text("⚠️ ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ ᴜʀʟ ɪs ɴᴏᴛ ᴄᴏɴғɪɢᴜʀᴇᴅ ᴡɪᴛʜ ʜᴛᴛᴘs ʏᴇᴛ.")
        if target_game:
            game_label = html.escape(GAME_LABELS.get(target_game, target_game.title()))
            return await message.reply_text(
                f"🕹️ <b>ʟᴀᴜɴᴄʜɪɴɢ {game_label}</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("▶ ᴘʟᴀʏ ɴᴏᴡ", web_app=WebAppInfo(url=f"{_WEBAPP_URL}/game?game={target_game}"))]]
                ),
            )
        return await message.reply_text(
            "🕹️ <b>ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ (13 ɢᴀᴍᴇs)</b>\n\n"
            "ʙᴇᴀᴛ ᴛɪʟᴇs · ɴᴇᴏɴ sɴᴀᴋᴇ · ғʟᴀᴘᴘʏ ʙᴇᴀᴛ · ʙʀɪᴄᴋ ʙʀᴇᴀᴋᴇʀ\n"
            "2048 ɴᴇᴏɴ · ᴍᴇᴍᴏʀʏ ʙᴇᴀᴛ · ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ · ʟᴜᴅᴏ ɴᴇᴏɴ\n"
            "ᴄʜᴇss ɴᴇᴏɴ · sᴘᴀᴄᴇ sʜᴏᴏᴛᴇʀ · ɴᴇᴏɴ ᴛᴇᴛʀɪs · sᴛᴀᴄᴋ ᴛᴏᴡᴇʀ · ᴡᴏʀᴅʟᴇ ɴᴇᴏɴ\n"
            "ᴄᴏᴍᴘᴇᴛᴇ ғᴏʀ #1 ᴏɴ ᴛʜᴇ ʟɪᴠᴇ ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ!",
            parse_mode=ParseMode.HTML,
            reply_markup=build_private_arcade_markup(),
        )

    bot_user = _bot_username()
    if target_game:
        game_label = html.escape(GAME_LABELS.get(target_game, target_game.title()))
        return await message.reply_text(
            f"🕹️ <b>{game_label}</b>\n\nᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴘʟᴀʏ {game_label} ᴀɴᴅ sᴇᴛ ʜɪɢʜ sᴄᴏʀᴇs ᴏɴ ᴛʜᴇ ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ!",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🎮 ᴘʟᴀʏ ɴᴏᴡ", url=f"https://t.me/{bot_user}?start=game_{target_game}")]]
            ),
        )
    return await message.reply_text(
        "🕹️ <b>ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ (13 ɢᴀᴍᴇs)</b>\n\n"
        "ʙᴇᴀᴛ ᴛɪʟᴇs · ɴᴇᴏɴ sɴᴀᴋᴇ · ғʟᴀᴘᴘʏ ʙᴇᴀᴛ · ʙʀɪᴄᴋ ʙʀᴇᴀᴋᴇʀ\n"
        "2048 ɴᴇᴏɴ · ᴍᴇᴍᴏʀʏ ʙᴇᴀᴛ · ᴛɪᴄ-ᴛᴀᴄ-ᴛᴏᴇ · ʟᴜᴅᴏ ɴᴇᴏɴ\n"
        "ᴄʜᴇss ɴᴇᴏɴ · sᴘᴀᴄᴇ sʜᴏᴏᴛᴇʀ · ɴᴇᴏɴ ᴛᴇᴛʀɪs · sᴛᴀᴄᴋ ᴛᴏᴡᴇʀ · ᴡᴏʀᴅʟᴇ ɴᴇᴏɴ\n"
        "ᴛᴀᴘ ʙᴇʟᴏᴡ ᴛᴏ ᴘʟᴀʏ!",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🎮 ᴏᴘᴇɴ ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ", url=f"https://t.me/{bot_user}?start=game")]]
        ),
    )


def _is_game_callback(_, __, query: CallbackQuery) -> bool:
    return bool(getattr(query, "game_short_name", None))


@app.on_callback_query(filters.create(_is_game_callback) & ~BANNED_USERS)
@capture_callback_err
async def game_callback(_, query: CallbackQuery):
    """Answer BotFather callback_game query with a signed score-sync URL."""
    if not query.from_user or not _WEBAPP_URL.startswith("https://"):
        return await query.answer("⚠️ Game temporarily unavailable.", show_alert=True)
    short = str(query.game_short_name or "").strip().lower()
    game_mode = _GAME_KEY_ALIASES.get(short, "beats")
    user = query.from_user
    payload = {
        "user_id": user.id,
        "name": (f"{user.first_name or ''} {user.last_name or ''}".strip() or "Player")[:48],
        "username": user.username or "",
    }
    if getattr(query, "inline_message_id", None):
        payload["inline_message_id"] = query.inline_message_id
    elif query.message:
        payload["chat_id"] = query.message.chat.id
        payload["message_id"] = query.message.id

    token = sign_game_launch(payload)
    game_url = f"{_WEBAPP_URL}/game?game={game_mode}&launch={token}" if token else f"{_WEBAPP_URL}/game?game={game_mode}"
    await query.answer(url=game_url)


@app.on_message(filters.command(["challenge", "arcadebattle"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_arcade_challenge(_, message: Message):
    """Post a group Neon Arcade battle challenge card for any of the 13 games."""
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else "beats"
    game_key = _GAME_KEY_ALIASES.get(arg, "beats")
    raw_label = GAME_LABELS.get(game_key, "Beat Tiles")
    label = html.escape(raw_label)
    challenger = message.from_user.mention if message.from_user else "Player"
    bot_user = _bot_username()
    if _WEBAPP_URL.startswith("https://"):
        btn = InlineKeyboardMarkup(
            [[InlineKeyboardButton(f"⚔️ ᴀᴄᴄᴇᴘᴛ {raw_label}", url=f"https://t.me/{bot_user}?start=game_{game_key}")]]
        )
    else:
        btn = None
    await message.reply_text(
        f"⚔️ <b>ɴᴇᴏɴ ᴀʀᴄᴀᴅᴇ ɢʀᴏᴜᴘ ᴄʜᴀʟʟᴇɴɢᴇ!</b>\n\n"
        f"• <b>ᴄʜᴀʟʟᴇɴɢᴇʀ :</b> {challenger}\n"
        f"• <b>ɢᴀᴍᴇ :</b> <code>{label}</code>\n\n"
        "ᴛᴀᴘ ʙᴇʟᴏᴡ, ꜱᴇᴛ ʏᴏᴜʀ ʜɪɢʜ ꜱᴄᴏʀᴇ &amp; ᴄʟᴀɪᴍ #1 ᴏɴ ᴛʜᴇ ʟᴇᴀᴅᴇʀʙᴏᴀʀᴅ! 🏆",
        parse_mode=ParseMode.HTML,
        reply_markup=btn,
    )


@app.on_message(
    filters.command("setmenubutton")
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cmd_setmenubutton(_, message: Message):
    """Set the bot's menu button to open the Mini App."""
    if not _WEBAPP_URL.startswith("https://"):
        return await message.reply_text(
            "⚠️ ᴡᴇʙᴀᴘᴘ_ᴜʀʟ ᴍᴜsᴛ sᴛᴀʀᴛ ᴡɪᴛʜ <code>https://</code>.",
            parse_mode=ParseMode.HTML,
        )
    try:
        await set_webapp_menu_button(app, f"{_WEBAPP_URL}/app")
        await message.reply_text(
            "✅ ᴍᴇɴᴜ ʙᴜᴛᴛᴏɴ ᴜᴘᴅᴀᴛᴇᴅ! ᴛᴀᴘ <b>🎵 ᴏᴘᴇɴ ᴀᴘᴘ</b> ɪɴ ᴘʀɪᴠᴀᴛᴇ ᴄʜᴀᴛ.",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        await message.reply_text(
            f"❌ ғᴀɪʟᴇᴅ ᴛᴏ sᴇᴛ ᴍᴇɴᴜ ʙᴜᴛᴛᴏɴ :\n<code>{html.escape(str(e))}</code>",
            parse_mode=ParseMode.HTML,
        )
