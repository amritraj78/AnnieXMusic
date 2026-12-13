# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
from pyrogram import Client, ContinuePropagation, StopPropagation, errors
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.handlers import ErrorHandler
from pyrogram.types import (
    BotCommand,
    BotCommandScopeAllChatAdministrators,
    BotCommandScopeChat,
    BotCommandScopeDefault,
)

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
    BotCommand("voteskip", "Vote to skip active VC track"),
    BotCommand("stop", "Stop playback and leave voice chat"),
    BotCommand("dedicate", "Dedicate a song to a group member"),
    BotCommand("confess", "Send an anonymous song confession"),
    BotCommand("roulette", "Play Mystery Song Roulette for XP"),
    BotCommand("save", "Bookmark current VC track to library"),
    BotCommand("favs", "Browse your bookmarked songs"),
    BotCommand("similar", "Queue songs similar to active track"),
    BotCommand("musicdna", "Generate visual Music DNA & Aura card"),
    BotCommand("livecaption", "Live synced lyrics ticker in chat"),
    BotCommand("clip", "Cut 5-30s MP3 ringtone clip from VC"),
    BotCommand("radio", "Start a curated Vibe Radio station"),
    BotCommand("gadd", "Add song to group shared playlist"),
    BotCommand("gplaylist", "Browse group shared playlist"),
    BotCommand("songbattle", "Start 2-song voting battle for VC"),
    BotCommand("ambient", "Stream ambient study/focus sounds"),
    BotCommand("pomodoro", "Start Pomodoro study focus timer"),
    BotCommand("npcard", "Generate 9:16 Now Playing story card"),
    BotCommand("quests", "View Daily Music & Arcade Quests"),
    BotCommand("queue", "Show queued tracks"),
    BotCommand("lyrics", "Fetch song lyrics"),
    BotCommand("song", "Download audio or video song"),
    BotCommand("artist", "Browse artist top hits"),
    BotCommand("twin", "Check music taste compatibility"),
    BotCommand("lyricquiz", "Finish-the-lyric trivia game"),
    BotCommand("djboard", "Group Top DJs & Hall of Fame"),
    BotCommand("findsong", "Identify song from audio/text"),
    BotCommand("vibe", "Like / vibe current VC track"),
    BotCommand("toptracks", "View group top hit charts"),
    BotCommand("wrapped", "Group and personal Music Wrapped"),
    BotCommand("importplaylist", "Save Spotify or YT playlist"),
    BotCommand("playplaylist", "Queue your Saved Library"),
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
    BotCommand("karaoke", "Instrumental vocal-remover karaoke FX"),
    BotCommand("concert", "Enable 3D concert hall reverb FX"),
    BotCommand("chipmunk", "Enable playful chipmunk pitch FX"),
    BotCommand("vaporwave", "Enable chilled vaporwave FX"),
    BotCommand("slowed", "Enable slowed and reverb audio FX"),
    BotCommand("nightcore", "Enable nightcore audio FX"),
    BotCommand("sleeptimer", "Auto stop VC after set minutes"),
    BotCommand("247", "Toggle 24/7 voice chat mode"),
    BotCommand("autoplay", "Toggle smart autoplay radio"),
    BotCommand("playmode", "Configure direct or inline play mode"),
    BotCommand("channelplay", "Link channel for channel VC mode"),
    BotCommand("vcinfo", "View participants in active voice chat"),
    BotCommand("app", "Open Velvet Aurora Music Mini App"),
    BotCommand("game", "Play 13-in-1 Neon Arcade games"),
    BotCommand("quiz", "Start Group Music Quiz game"),
    BotCommand("challenge", "Challenge group in Neon Arcade"),
    BotCommand("rps", "Play Rock Paper Scissors game"),
    BotCommand("wordchain", "Start Word Chain Antakshari game"),
    BotCommand("auth", "Authorize user for VC controls"),
    BotCommand("unauth", "Remove user VC control authorization"),
    BotCommand("authlist", "List authorized VC control users"),
    BotCommand("settings", "Open group player settings"),
    BotCommand("reload", "Refresh admin list cache"),
    BotCommand("reboot", "Reset group queue and VC state"),
    BotCommand("stats", "View bot and database statistics"),
    BotCommand("ping", "Check bot latency and uptime"),
    BotCommand("repo", "View bot repository and support links"),
]

_ADMIN_BOT_COMMANDS = [
    c for c in _DEFAULT_BOT_COMMANDS
] + [
    BotCommand("vquality", "Set VC video resolution 480p or 720p"),
    BotCommand("playnext", "Insert a song at #1 Up Next in queue"),
    BotCommand("remove", "Remove an upcoming track from queue"),
    BotCommand("move", "Reorder queued tracks in VC"),
    BotCommand("jump", "Jump straight to queued track #N"),
    BotCommand("fairqueue", "Limit upcoming tracks per member"),
    BotCommand("requestmode", "Require admin approval for song requests"),
    BotCommand("autolevel", "Balance VC loudness automatically"),
    BotCommand("autotrim", "Trim leading dead silence in VC"),
    BotCommand("autodj", "Enable AI DJ voice transitions"),
    BotCommand("cleanmode", "Filter spam/earrape tracks in VC"),
    BotCommand("cleanplayer", "Auto-delete previous Now Playing card"),
    BotCommand("partytime", "Schedule group listening party"),
    BotCommand("partylink", "Mirror playback with another group"),
]

_OWNER_BOT_COMMANDS = _DEFAULT_BOT_COMMANDS + [
    BotCommand("auto", "Owner Auto-Pilot panel & complete command list"),
    BotCommand("storage", "View RAM, Disk, MongoDB & backup status"),
    BotCommand("backup", "Export MongoDB & offload tracks to group"),
    BotCommand("restore", "Verify or restore Telegram group backup"),
    BotCommand("setcookies", "Set persistent YouTube Netscape cookies"),
    BotCommand("cookiestatus", "Check YouTube cookies and shield status"),
    BotCommand("selfheal", "Inspect watchdog and self-heal status"),
    BotCommand("autoupdate", "Configure idle-safe auto updates"),
]


async def _global_dispatch_error(client, exception, update_handler=None, update=None, users=None, chats=None):
    """Route any unhandled plugin/dispatcher exception into the self-healing engine."""
    if isinstance(exception, (asyncio.CancelledError, StopPropagation, ContinuePropagation)):
        return
    try:
        from AnnieXMedia.utils.exceptions import is_ignored_error

        if is_ignored_error(exception) or type(exception).__name__ in ("MessageNotModified", "QueryIdInvalid"):
            return
    except Exception:
        pass
    chat_id = None
    try:
        if isinstance(chats, dict) and chats:
            first_cid = next(iter(chats.keys()))
            if isinstance(first_cid, int) and first_cid > 0:
                chat_obj = chats[first_cid]
                if "Channel" in type(chat_obj).__name__:
                    chat_id = int(f"-100{first_cid}")
                elif "Chat" in type(chat_obj).__name__:
                    chat_id = -first_cid
    except Exception:
        pass
    try:
        from AnnieXMedia.core.self_heal import report_and_heal_error

        h_name = getattr(getattr(update_handler, "callback", None), "__name__", "dispatcher")
        report_and_heal_error(exception, source=f"handler:{h_name}", chat_id=chat_id)
    except Exception:
        pass
    LOGGER(__name__).debug(
        f"Handled dispatcher error ({type(exception).__name__}): {redact_secrets(str(exception))[:200]}"
    )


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
        with contextlib.suppress(Exception):
            self.add_handler(ErrorHandler(_global_dispatch_error))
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
                parse_mode=ParseMode.HTML,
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
        """Automatically populate scoped Telegram slash command menus on startup."""
        try:
            async def _safe_set(cmds, scope):
                with contextlib.suppress(Exception):
                    await self.set_bot_commands(cmds, scope=scope)

            tasks = [
                self.set_bot_commands(_DEFAULT_BOT_COMMANDS, scope=BotCommandScopeDefault()),
                _safe_set(_ADMIN_BOT_COMMANDS, BotCommandScopeAllChatAdministrators()),
            ]
            if config.OWNER_ID:
                tasks.append(_safe_set(_OWNER_BOT_COMMANDS, BotCommandScopeChat(config.OWNER_ID)))
            await asyncio.gather(*tasks)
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
                with contextlib.suppress(Exception):
                    await self.disconnect()
                await asyncio.sleep(max(wait_s, 1) + 0.5)
            except (asyncio.TimeoutError, OSError, errors.RPCError):
                if attempt >= 2:
                    raise
                with contextlib.suppress(Exception):
                    await self.disconnect()
                await asyncio.sleep(2.0 * (attempt + 1))
        me = await self.get_me()
        self.username, self.id = me.username, me.id
        self.name = f"{me.first_name} {me.last_name or ''}".strip()
        self.mention = me.mention

        async def _check_logger_step():
            if await self.announce_logger_boot():
                try:
                    member = await self.get_chat_member(config.LOGGER_ID, self.id)
                    if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                        LOGGER(__name__).warning("⚠️ Bot is not promoted as admin in LOGGER_ID; some log features may be limited.")
                except Exception as e:
                    LOGGER(__name__).warning(f"⚠️ Could not check admin status in log group: {redact_secrets(str(e))}")

        async def _set_menu_step():
            if config.WEBAPP_URL.startswith("https://"):
                try:
                    from AnnieXMedia.core.webapp_auth import set_webapp_menu_button

                    await set_webapp_menu_button(self, f"{config.WEBAPP_URL}/app")
                    LOGGER(__name__).info(f"🌐 Telegram WebApp Menu Button set to {config.WEBAPP_URL}/app")
                except Exception as e:
                    LOGGER(__name__).warning(f"⚠️ Could not set WebApp Menu Button: {redact_secrets(str(e))}")

        await asyncio.gather(_check_logger_step(), self._register_bot_commands(), _set_menu_step())

        LOGGER(__name__).info(f"✅ Music Bot started as {self.name} (@{self.username})")
