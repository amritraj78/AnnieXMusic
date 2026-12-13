# Authored By Certified Coders © 2025
from typing import Optional
from pyrogram.enums import MessageEntityType
from pyrogram.types import Message, User

from AnnieXMedia import app


async def extract_user(m: Message) -> Optional[User]:
    replied = m.reply_to_message
    if replied and getattr(replied, "forum_topic_created", None):
        replied = None

    if len(m.command or []) > 1:
        user_input = m.command[1].strip()
        if m.entities:
            for ent in m.entities:
                if ent.type == MessageEntityType.TEXT_MENTION and ent.user:
                    return ent.user
        try:
            target = int(user_input) if user_input.isdecimal() else user_input
            user = await app.get_users(target)
            return user[0] if isinstance(user, list) and user else user
        except Exception:
            return None

    if replied:
        return replied.from_user

    return None
