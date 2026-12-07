# Authored By Certified Coders © 2025
from urllib.parse import urlparse

from pyrogram.types import InlineKeyboardButton, WebAppInfo

import config
from AnnieXMedia import app


def _bot_username() -> str:
    return str(getattr(app, "username", None) or config.BOT_USERNAME or "").strip().lstrip("@")


def _valid_https_base(raw_url: str) -> str:
    cleaned = str(raw_url or "").strip().rstrip("/")
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme == "https" and parsed.netloc:
        return cleaned
    return ""


def start_panel(_):
    uname = _bot_username()
    row = []
    if uname:
        row.append(
            InlineKeyboardButton(
                text=_["S_B_1"], url=f"https://t.me/{uname}?startgroup=true"
            )
        )
    row.append(InlineKeyboardButton(text=_["S_B_2"], url=config.SUPPORT_CHANNEL))
    return [row]


def private_panel(_):
    uname = _bot_username()
    try:
        owner_id = int(getattr(config, "OWNER_ID", 0) or 0)
    except (TypeError, ValueError):
        owner_id = 0
    owner_url = f"tg://openmessage?user_id={owner_id}" if owner_id > 0 else config.SUPPORT_CHAT
    buttons = []
    if uname:
        buttons.append(
            [
                InlineKeyboardButton(
                    text=_["S_B_1"],
                    url=f"https://t.me/{uname}?startgroup=true",
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(text=_["S_B_7"], url=owner_url),
            InlineKeyboardButton(text=_["S_B_4"], url=config.SUPPORT_CHAT),
        ]
    )
    webapp_url = _valid_https_base(getattr(config, "WEBAPP_URL", ""))
    if webapp_url:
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
