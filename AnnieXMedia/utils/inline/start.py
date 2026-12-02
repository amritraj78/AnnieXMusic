# Authored By Certified Coders © 2025
from pyrogram.types import InlineKeyboardButton, WebAppInfo

import config
from AnnieXMedia import app


def _bot_username() -> str:
    return getattr(app, "username", None) or config.BOT_USERNAME


def start_panel(_):
    buttons = [
        [
            InlineKeyboardButton(
                text=_["S_B_1"], url=f"https://t.me/{_bot_username()}?startgroup=true"
            ),
            InlineKeyboardButton(text=_["S_B_2"], url=config.SUPPORT_CHANNEL),
        ],
    ]
    return buttons


def private_panel(_):
    buttons = [
        [
            InlineKeyboardButton(
                text=_["S_B_1"],
                url=f"https://t.me/{_bot_username()}?startgroup=true",
            )
        ],
        [
            InlineKeyboardButton(text=_["S_B_7"], url=f"tg://openmessage?user_id={config.OWNER_ID}"),
            InlineKeyboardButton(text=_["S_B_4"], url=config.SUPPORT_CHAT),
        ],
    ]
    webapp_url = str(getattr(config, "WEBAPP_URL", "") or "")
    if webapp_url.startswith("https://"):
        buttons.append(
            [
                InlineKeyboardButton("🎵 Mini App", web_app=WebAppInfo(url=f"{webapp_url}/app")),
                InlineKeyboardButton("🕹️ Neon Arcade", web_app=WebAppInfo(url=f"{webapp_url}/game")),
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(text=_["S_B_3"], callback_data="open_help"),
        ]
    )
    return buttons
