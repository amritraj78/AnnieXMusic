# Authored By Certified Coders © 2025
import asyncio
from datetime import datetime
from typing import Optional

from pyrogram.enums import ChatType
from pyrogram.errors import FloodWait

import config
from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController, autoend
from AnnieXMedia.core.self_heal import report_and_heal_error
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.database import (
    get_client,
    group_assistant,
    is_247,
    is_active_chat,
    is_autoend,
    is_autoleave,
)

_leave_task: Optional[asyncio.Task] = None
_end_task: Optional[asyncio.Task] = None


async def auto_leave():
    interval = max(60, int(getattr(config, "AUTO_LEAVE_ASSISTANT_TIME", 600) or 600))
    while True:
        await asyncio.sleep(interval)
        try:
            if not await is_autoleave():
                continue
            from AnnieXMedia.core.userbot import assistants

            for num in list(assistants):
                client = await get_client(num)
                if not client or not getattr(client, "is_connected", False):
                    continue
                left = 0
                try:
                    async for i in client.get_dialogs():
                        chat = getattr(i, "chat", None)
                        if not chat:
                            continue
                        if chat.type in (
                            ChatType.SUPERGROUP,
                            ChatType.GROUP,
                            ChatType.FORUM,
                            ChatType.CHANNEL,
                        ):
                            if chat.id not in (config.LOGGER_ID, -1004478038866):
                                if left >= 20:
                                    break
                                flag_247, flag_active = await asyncio.gather(
                                    is_247(chat.id),
                                    is_active_chat(chat.id),
                                )
                                if flag_247 or flag_active:
                                    continue
                                if True:
                                    try:
                                        await client.leave_chat(chat.id)
                                        left += 1
                                    except FloodWait as fw:
                                        wait_s = int(getattr(fw, "value", 0) or 0)
                                        if wait_s <= 15:
                                            await asyncio.sleep(max(wait_s, 1))
                                            continue
                                        break
                                    except Exception:
                                        continue
                except Exception as exc:
                    LOGGER(__name__).debug("auto_leave dialog sweep failed for slot %s: %s", num, exc)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            report_and_heal_error(exc, source="autoleave.auto_leave")


async def auto_end():
    while True:
        await asyncio.sleep(5)
        try:
            ender = await is_autoend()
            if not ender:
                continue
            now = datetime.now()
            for chat_id in list(autoend.keys()):
                timer = autoend.get(chat_id)
                if not timer or not isinstance(timer, datetime):
                    autoend.pop(chat_id, None)
                    continue
                if now > timer:
                    autoend.pop(chat_id, None)
                    flag_active, flag_247 = await asyncio.gather(
                        is_active_chat(chat_id),
                        is_247(chat_id),
                    )
                    if not flag_active or flag_247:
                        continue
                    try:
                        assistant = await group_assistant(StreamController, chat_id)
                        if assistant is not None:
                            users = len(await assistant.get_participants(chat_id))
                            if users > 1:
                                continue
                    except Exception:
                        continue
                    try:
                        await StreamController.stop_stream(chat_id)
                    except Exception as exc:
                        LOGGER(__name__).debug("auto_end stop_stream failed for %s: %s", chat_id, exc)
                        continue
                    try:
                        await app.send_message(
                            chat_id,
                            "» ʙᴏᴛ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ʟᴇғᴛ ᴠɪᴅᴇᴏᴄʜᴀᴛ ʙᴇᴄᴀᴜsᴇ ɴᴏ ᴏɴᴇ ᴡᴀs ʟɪsᴛᴇɴɪɴɢ ᴏɴ ᴠɪᴅᴇᴏᴄʜᴀᴛ.",
                        )
                    except Exception:
                        continue
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            report_and_heal_error(exc, source="autoleave.auto_end")


def ensure_autoleave_tasks() -> bool:
    """Start or restart autoleave/autoend background tasks if stopped. Return True if restarted."""
    global _leave_task, _end_task
    started = False
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return False
    if _leave_task is None or _leave_task.done():
        _leave_task = loop.create_task(auto_leave(), name="auto-leave")
        started = True
    if _end_task is None or _end_task.done():
        _end_task = loop.create_task(auto_end(), name="auto-end")
        started = True
    return started


ensure_autoleave_tasks()
