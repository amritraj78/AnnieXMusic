# Authored By Certified Coders © 2025
import asyncio
import html
from pyrogram import Client, errors
from pyrogram.enums import ChatMemberStatus
from pyrogram.types import BotCommand

import config
from AnnieXMedia.core.security import redact_secrets
from ..logging import LOGGER


_DEFAULT_BOT_COMMANDS = [
    BotCommand("start", "Start the music bot"),
    BotCommand("help", "Browse commands and controls"),
    BotCommand("play", "Play audio song or URL in voice chat"),
    BotCommand("vplay", "Play video stream in voice chat"),
    BotCommand("cplay", "Play audio in linked channel VC"),
    BotCommand("cvplay", "Play video in linked channel VC"),
    BotCommand("playforce", "Force play song immediately"),
    BotCommand("pause", "Pause current playback"),
    BotCommand("resume", "Resume paused playback"),
    BotCommand("skip", "Skip to next track"),
    BotCommand("stop", "Stop playback and leave voice chat"),
    BotCommand("queue", "Show queued tracks"),
    BotCommand("seek", "Seek playback forward"),
    BotCommand("seekback", "Seek playback backward"),
    BotCommand("shuffle", "Shuffle queued tracks"),
    BotCommand("loop", "Repeat current song or queue"),
    BotCommand("speed", "Adjust playback speed"),
    BotCommand("volume", "Adjust VC volume 10 to 200 percent"),
    BotCommand("bass", "Enable bass boost DSP audio FX"),
    BotCommand("8d", "Enable 8D surround audio FX"),
    BotCommand("lofi", "Enable warm Lofi vinyl audio FX"),
    BotCommand("vocal", "Enable crystal vocal boost audio FX"),
    BotCommand("slowed", "Enable slowed and reverb audio FX"),
    BotCommand("nightcore", "Enable nightcore audio FX"),
    BotCommand("sleeptimer", "Auto stop VC after set minutes"),
    BotCommand("247", "Toggle 24/7 voice chat mode"),
    BotCommand("autoplay", "Toggle smart autoplay radio"),
    BotCommand("playmode", "Configure direct or inline play mode"),
    BotCommand("app", "Open Velvet Aurora Music Mini App"),
    BotCommand("game", "Play 13-in-1 Neon Arcade games"),
    BotCommand("rps", "Play Rock Paper Scissors game"),
    BotCommand("wordchain", "Start Word Chain Antakshari game"),
    BotCommand("auth", "Authorize user for VC controls"),
    BotCommand("settings", "Open group player settings"),
    BotCommand("reload", "Refresh admin list cache"),
    BotCommand("reboot", "Reset group queue and VC state"),
    BotCommand("stats", "View bot and database statistics"),
    BotCommand("ping", "Check bot latency and uptime"),
    BotCommand("selfheal", "Inspect watchdog and self-heal status"),
    BotCommand("autoupdate", "Configure idle-safe auto updates"),
]


class MusicBotClient(Client):
    def __init__(self):
        super().__init__(
            name="AnnieXMusic",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            bot_token=config.BOT_TOKEN,
            workers=4,
            max_concurrent_transmissions=2,
            max_message_cache_size=120,
            max_topic_cache_size=64,
            max_sticker_set_name_cache_size=64,
            fetch_stories=False,
        )
        self.id = 0
        self.username = None
        self.name = None
        self.mention = None
        self._logger_boot_announced = False
        LOGGER(__name__).info("Bot client initialized.")

    async def announce_logger_boot(self) -> bool:
        """Send startup notice to LOGGER_ID without crashing if group is temporarily unavailable."""
        if not config.LOGGER_ID:
            return False
        try:
            await self.send_message(
                config.LOGGER_ID,
                (
                    f"<u><b>» {self.mention} ʙᴏᴛ sᴛᴀʀᴛᴇᴅ :</b></u>\n\n"
                    f"ɪᴅ : <code>{self.id}</code>\n"
                    f"ɴᴀᴍᴇ : {html.escape(self.name or '')}\n"
                    f"ᴜsᴇʀɴᴀᴍᴇ : @{html.escape(self.username or '')}"
                ),
            )
            self._logger_boot_announced = True
            return True
        except (errors.ChannelInvalid, errors.PeerIdInvalid):
            LOGGER(__name__).warning("⚠️ Bot cannot access LOGGER_ID yet – add & promote it when ready.")
        except Exception as exc:
            LOGGER(__name__).warning(
                f"⚠️ Log group notification skipped at startup ({type(exc).__name__}); will retry automatically."
            )
        return False

    async def _register_bot_commands(self) -> None:
        """Automatically populate Telegram slash command menu on startup."""
        try:
            await self.set_bot_commands(_DEFAULT_BOT_COMMANDS)
            LOGGER(__name__).info("📋 Registered Telegram slash commands menu automatically.")
        except Exception as exc:
            LOGGER(__name__).debug(f"Bot command menu registration skipped: {redact_secrets(str(exc))}")

    async def start(self):
        for attempt in range(3):
            try:
                await super().start()
                break
            except errors.FloodWait as fw:
                wait_s = int(getattr(fw, "value", 0) or 0)
                if attempt >= 2 or wait_s > 20:
                    raise
                await asyncio.sleep(max(wait_s, 1) + 0.5)
            except (asyncio.TimeoutError, OSError, errors.RPCError):
                if attempt >= 2:
                    raise
                await asyncio.sleep(2.0 * (attempt + 1))
        me = await self.get_me()
        self.username, self.id = me.username, me.id
        self.name = f"{me.first_name} {me.last_name or ''}".strip()
        self.mention = me.mention

        if await self.announce_logger_boot():
            try:
                member = await self.get_chat_member(config.LOGGER_ID, self.id)
                if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                    LOGGER(__name__).warning("⚠️ Bot is not promoted as admin in LOGGER_ID; some log features may be limited.")
            except Exception as e:
                LOGGER(__name__).warning(f"⚠️ Could not check admin status in log group: {redact_secrets(str(e))}")

        await self._register_bot_commands()

        if config.WEBAPP_URL.startswith("https://"):
            try:
                from AnnieXMedia.core.webapp_auth import set_webapp_menu_button

                await set_webapp_menu_button(self, f"{config.WEBAPP_URL}/app")
                LOGGER(__name__).info(f"🌐 Telegram WebApp Menu Button set to {config.WEBAPP_URL}/app")
            except Exception as e:
                LOGGER(__name__).warning(f"⚠️ Could not set WebApp Menu Button: {redact_secrets(str(e))}")

        LOGGER(__name__).info(f"✅ Music Bot started as {self.name} (@{self.username})")
