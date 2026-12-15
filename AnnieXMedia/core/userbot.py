# Authored By Certified Coders © 2025
import asyncio
import contextlib
from typing import Optional
from pyrogram import Client

import config
from AnnieXMedia.core.security import redact_secrets

from ..logging import LOGGER

assistants = []
assistantids = []

GROUPS_TO_JOIN = [
    "amrit_feel",
    "privatethink",
]


def _make_assistant(name: str, session_str: Optional[str]) -> Optional[Client]:
    s = (session_str or "").strip()
    if not s or s.lower() == "none":
        return None
    return Client(
        name,
        config.API_ID,
        config.API_HASH,
        session_string=s,
        no_updates=False,
        workers=2,
        max_concurrent_transmissions=1,
        max_message_cache_size=40,
        max_topic_cache_size=16,
        max_sticker_set_name_cache_size=16,
        fetch_stories=False,
        fetch_stickers=False,
    )


class Userbot:
    def __init__(self):
        self.one = _make_assistant("AnnieAssis1", config.STRING1)
        self.two = _make_assistant("AnnieAssis2", config.STRING2)
        self.three = _make_assistant("AnnieAssis3", config.STRING3)
        self.four = _make_assistant("AnnieAssis4", config.STRING4)
        self.five = _make_assistant("AnnieAssis5", config.STRING5)

    async def start_assistant(self, client: Optional[Client], index: int):
        if client is None:
            return

        try:
            is_init = getattr(client, "is_initialized", None)
            if not getattr(client, "is_connected", False):
                if not is_init:
                    await client.start()
                else:
                    await client.connect()
            elif is_init is False:
                await client.start()
            async def _join_g(grp: str) -> None:
                with contextlib.suppress(Exception):
                    await client.join_chat(grp)

            async def _notify_log() -> None:
                try:
                    await client.send_message(
                        config.LOGGER_ID, f"Annie's Assistant {index} Started"
                    )
                except Exception:
                    LOGGER(__name__).warning(
                        f"Assistant {index} can't access the log group. Please ensure assistant is added to LOGGER_ID."
                    )

            me, *_ = await asyncio.gather(
                client.get_me(),
                _notify_log(),
                *(_join_g(g) for g in GROUPS_TO_JOIN),
            )
            client.id, client.name, client.username = me.id, me.first_name, me.username
            if index not in assistants:
                assistants.append(index)
            if me.id not in assistantids:
                assistantids.append(me.id)

            LOGGER(__name__).info(f"Assistant {index} Started as {client.name}")

        except Exception as e:
            clean_err = redact_secrets(str(e))[:200]
            LOGGER(__name__).error(f"Failed to start Assistant {index}: {clean_err}")
            try:
                from AnnieXMedia.core.self_heal import (
                    is_permanent_auth_error,
                    mark_assistant_revoked,
                    report_and_heal_error,
                )

                if is_permanent_auth_error(e):
                    await mark_assistant_revoked(index, e, source="userbot_start")
                else:
                    report_and_heal_error(e, source=f"userbot_start_{index}")
            except Exception:
                pass

    async def start(self):
        LOGGER(__name__).info("Starting Annie's Assistants...")
        await asyncio.gather(
            *(
                self.start_assistant(client, idx)
                for idx, client in enumerate((self.one, self.two, self.three, self.four, self.five), 1)
                if client is not None
            )
        )

    async def stop(self):
        LOGGER(__name__).info("Stopping Assistants...")

        async def _stop_one(client) -> None:
            try:
                await client.stop()
            except Exception as e:
                LOGGER(__name__).warning(f"Error while stopping assistant: {redact_secrets(str(e))}")

        await asyncio.gather(
            *(
                _stop_one(client)
                for client in (self.one, self.two, self.three, self.four, self.five)
                if client is not None
                and (getattr(client, "is_connected", False) or getattr(client, "is_initialized", False))
            )
        )
