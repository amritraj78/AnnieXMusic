# Authored By Certified Coders © 2025
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
import config
from AnnieXMedia import app


TOTAL_SECTIONS = 30

ROLE_SECTIONS = {
    "members": (7, 10, 12, 13, 17, 19, 20, 21, 22, 24, 25, 27, 29),
    "admins": (1, 2, 3, 6, 15, 16, 18, 23, 26, 28),
    "owner": (4, 5, 8, 9, 11, 14, 30),
}


def _role_filter_row(active_role: str = "") -> list[InlineKeyboardButton]:
    labels = (
        ("members", "👥 ᴍᴇᴍʙᴇʀꜱ"),
        ("admins", "🛡️ ᴀᴅᴍɪɴꜱ"),
        ("owner", "👑 ᴏᴡɴᴇʀ"),
    )
    return [
        InlineKeyboardButton(
            text=f"• {lbl} •" if key == active_role else lbl,
            callback_data=f"help_role:{key}",
        )
        for key, lbl in labels
    ]


def generate_help_buttons(_, start: int, end: int, current_page: int):
    """Create a grid of three buttons per row for the given range."""
    buttons, per_row = [], 3
    for idx, i in enumerate(range(start, end + 1)):
        if idx % per_row == 0:
            buttons.append([])
        buttons[-1].append(
            InlineKeyboardButton(
                text=_[f"H_B_{i}"],
                callback_data=f"help_callback hb{i}_p{current_page}"
            )
        )
    return buttons


def first_page(_):
    buttons = [_role_filter_row()]
    buttons.extend(generate_help_buttons(_, 1, 15, current_page=1))
    buttons.append(
        [
            InlineKeyboardButton(text="📚 ᴄᴏᴍᴍᴀɴᴅ ʜᴜʙ", callback_data="auto_panel|hub|help"),
        ]
    )
    buttons.append(
        [
            InlineKeyboardButton(text="🔙 ʙᴀᴄᴋ", callback_data="back_to_main"),
            InlineKeyboardButton(text="๏ ɴᴇxᴛ ๏", callback_data="help_next_2")
        ]
    )
    return InlineKeyboardMarkup(buttons)


def second_page(_):
    buttons = [_role_filter_row()]
    buttons.extend(generate_help_buttons(_, 16, TOTAL_SECTIONS, current_page=2))
    buttons.append(
        [
            InlineKeyboardButton(text="📚 ᴄᴏᴍᴍᴀɴᴅ ʜᴜʙ", callback_data="auto_panel|hub|help"),
        ]
    )
    buttons.append(
        [
            InlineKeyboardButton(text="🔙 ʙᴀᴄᴋ", callback_data="help_prev_1"),
            InlineKeyboardButton(text="🏠 ᴍᴇɴᴜ", callback_data="back_to_main")
        ]
    )
    return InlineKeyboardMarkup(buttons)


def role_page(_, role_key: str):
    """Render filtered help categories for Members, Admins, or Owner/Sudo."""
    norm_role = role_key if role_key in ROLE_SECTIONS else "members"
    sec_ids = ROLE_SECTIONS[norm_role]
    buttons = [_role_filter_row(active_role=norm_role)]
    for idx, sec_id in enumerate(sec_ids):
        if idx % 3 == 0:
            buttons.append([])
        buttons[-1].append(
            InlineKeyboardButton(
                text=_[f"H_B_{sec_id}"],
                callback_data=f"help_callback hb{sec_id}_r{norm_role}",
            )
        )
    buttons.append(
        [
            InlineKeyboardButton(text="🔙 ʙᴀᴄᴋ", callback_data="help_back_1"),
            InlineKeyboardButton(text="📚 ᴄᴏᴍᴍᴀɴᴅ ʜᴜʙ", callback_data="auto_panel|hub|help"),
            InlineKeyboardButton(text="🏠 ᴍᴇɴᴜ", callback_data="back_to_main"),
        ]
    )
    return InlineKeyboardMarkup(buttons)


def action_sub_menu(_, current_page):
    origin = str(current_page)
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text=_["H_B_S_1"],
                    callback_data=f"action_prom_{origin}"
                ),
                InlineKeyboardButton(
                    text=_["H_B_S_2"],
                    callback_data=f"action_pun_{origin}"
                )
            ],
            [
                InlineKeyboardButton(
                    text=_["BACK_BUTTON"],
                    callback_data=f"help_back_{origin}"
                )
            ]
        ]
    )


def help_back_markup(_, current_page):
    origin = str(current_page)
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    text=_["BACK_BUTTON"],
                    callback_data=f"help_back_{origin}"
                ),
                InlineKeyboardButton(
                    text=_["CLOSE_BUTTON"],
                    callback_data="close"
                ),
            ]
        ]
    )


def private_help_panel(_):
    bot_user = str(getattr(app, "username", None) or config.BOT_USERNAME or "").strip().lstrip("@")
    btn = (
        InlineKeyboardButton(text=_["S_B_3"], url=f"https://t.me/{bot_user}?start=help")
        if bot_user
        else InlineKeyboardButton(text=_["S_B_3"], callback_data="open_help")
    )
    return [[btn]]
