# Authored By Certified Coders © 2025
import re
from os import getenv
from dotenv import load_dotenv
from pyrogram import filters

# Load environment variables from .env file
load_dotenv()


def _env_int(name: str, default: int) -> int:
    val = getenv(name)
    if val is None or not str(val).strip():
        return default
    try:
        return int(str(val).strip())
    except ValueError:
        return default


# ── Core bot config ────────────────────────────────────────────────────────────
API_ID = _env_int("API_ID", 27798659)
API_HASH = getenv("API_HASH") or "26100c77cee02e5e34b2bbee58440f86"
BOT_TOKEN = getenv("BOT_TOKEN")

OWNER_ID = _env_int("OWNER_ID", 7576534973)
OWNER_USERNAME = (getenv("OWNER_USERNAME") or "ex_amrit").lstrip("@")
BOT_USERNAME = (getenv("BOT_USERNAME") or "AnnieXRobot").lstrip("@")
BOT_NAME = getenv("BOT_NAME") or "˹𝐀ɴɴɪᴇ ✘ 𝙼ᴜsɪᴄ˼ ♪"
ASSUSERNAME = (getenv("ASSUSERNAME") or "musicxannie").lstrip("@")

# ── Database & logging ─────────────────────────────────────────────────────────
MONGO_DB_URI = getenv("MONGO_DB_URI")
LOGGER_ID = _env_int("LOGGER_ID", -1004478038866)

# ── Limits (durations in min/sec; sizes in bytes) ──────────────────────────────
DURATION_LIMIT_MIN = _env_int("DURATION_LIMIT", 300)
SONG_DOWNLOAD_DURATION = _env_int("SONG_DOWNLOAD_DURATION", 1200)
SONG_DOWNLOAD_DURATION_LIMIT = _env_int("SONG_DOWNLOAD_DURATION_LIMIT", 1800)
TG_AUDIO_FILESIZE_LIMIT = _env_int("TG_AUDIO_FILESIZE_LIMIT", 157286400)
TG_VIDEO_FILESIZE_LIMIT = _env_int("TG_VIDEO_FILESIZE_LIMIT", 1288490189)
PLAYLIST_FETCH_LIMIT = _env_int("PLAYLIST_FETCH_LIMIT", 30)
MAX_QUEUE_SIZE = max(10, _env_int("MAX_QUEUE_SIZE", 100))

# ── External APIs ──────────────────────────────────────────────────────────────
COOKIE_URL = getenv("COOKIE_URL")  # required (paste link)
API_URL = getenv("API_URL")        # optional
VIDEO_API_URL = getenv("VIDEO_API_URL")  # optional
API_KEY = getenv("API_KEY")        # optional
DEEP_API = getenv("DEEP_API")      # optional
AUDD_API_TOKEN = getenv("AUDD_API_TOKEN")  # optional audio recognition API key

# ── Hosting / deployment ───────────────────────────────────────────────────────
HEROKU_APP_NAME = getenv("HEROKU_APP_NAME")
HEROKU_API_KEY = getenv("HEROKU_API_KEY")
WEBAPP_URL = (getenv("WEBAPP_URL") or "https://anniexmusic-animeworlds-667336a7.apps.mistral.run").rstrip("/")
GAME_SHORT_NAME = (getenv("GAME_SHORT_NAME") or "anniexgame").strip()

# ── Git / updates ──────────────────────────────────────────────────────────────
UPSTREAM_REPO = getenv("UPSTREAM_REPO") or "https://github.com/amritraj78/AnnieXMusic"
UPSTREAM_BRANCH = getenv("UPSTREAM_BRANCH") or "Master"
GIT_TOKEN = getenv("GIT_TOKEN")  # needed if repo is private

# ── Support links ──────────────────────────────────────────────────────────────
SUPPORT_CHANNEL = getenv("SUPPORT_CHANNEL") or "https://t.me/privatethink"
SUPPORT_CHAT = getenv("SUPPORT_CHAT") or "https://t.me/amrit_feel"

# ── Assistant auto-leave & Self-healing ────────────────────────────────────────
AUTO_LEAVING_ASSISTANT = getenv("AUTO_LEAVING_ASSISTANT", "False").strip().lower() in ("true", "1", "yes")
AUTO_LEAVE_ASSISTANT_TIME = _env_int("ASSISTANT_LEAVE_TIME", 3600)
AUTOPLAY_DEFAULT = getenv("AUTOPLAY_DEFAULT", "True").strip().lower() in ("true", "1", "yes")
AUTO_UPDATE = getenv("AUTO_UPDATE", "False").strip().lower() in ("true", "1", "yes")
AUTO_UPDATE_INTERVAL = max(300, _env_int("AUTO_UPDATE_INTERVAL", 3600))
KEEP_ALIVE_INTERVAL = max(60, _env_int("KEEP_ALIVE_INTERVAL", 180))
SELF_HEAL_INTERVAL = max(20, _env_int("SELF_HEAL_INTERVAL", 45))

# ── Debug ──────────────────────────────────────────────────────────────────────
DEBUG_IGNORE_LOG = True

# ── Spotify (optional) ─────────────────────────────────────────────────────────
SPOTIFY_CLIENT_ID = getenv("SPOTIFY_CLIENT_ID", "22b6125bfe224587b722d6815002db2b")
SPOTIFY_CLIENT_SECRET = getenv("SPOTIFY_CLIENT_SECRET", "c9c63c6fbf2f467c8bc68624851e9773")

# ── Session strings (optional) ─────────────────────────────────────────────────
STRING1 = getenv("STRING_SESSION")
STRING2 = getenv("STRING_SESSION2")
STRING3 = getenv("STRING_SESSION3")
STRING4 = getenv("STRING_SESSION4")
STRING5 = getenv("STRING_SESSION5")

# ── Media assets ───────────────────────────────────────────────────────────────
START_VIDS = [
    "https://telegra.ph/file/9b7e1b820c72a14d90be7.mp4",
    "https://telegra.ph/file/72f349b1386d6d9374a38.mp4",
    "https://telegra.ph/file/a4d90b0cb759b67d68644.mp4",
]
STICKERS = [
    "CAACAgUAAx0Cd6nKUAACASBl_rnalOle6g7qS-ry-aZ1ZpVEnwACgg8AAizLEFfI5wfykoCR4h4E",
    "CAACAgUAAx0Cd6nKUAACATJl_rsEJOsaaPSYGhU7bo7iEwL8AAPMDgACu2PYV8Vb8aT4_HUPHgQ",
]
HELP_IMG_URL = "https://files.catbox.moe/yg2vky.jpg"
PING_VID_URL = "https://files.catbox.moe/3ivvgo.mp4"
PLAYLIST_IMG_URL = "https://files.catbox.moe/yhaja5.jpg"
STATS_VID_URL = "https://telegra.ph/file/e2ab6106ace2e95862372.mp4"
TELEGRAM_AUDIO_URL = "https://files.catbox.moe/mlztag.jpg"
TELEGRAM_VIDEO_URL = "https://files.catbox.moe/tiss2b.jpg"
STREAM_IMG_URL = "https://files.catbox.moe/1d3da7.jpg"
SOUNCLOUD_IMG_URL = "https://files.catbox.moe/zhymxl.jpg"
YOUTUBE_IMG_URL = "https://files.catbox.moe/veykzq.jpg"
SPOTIFY_ARTIST_IMG_URL = SPOTIFY_ALBUM_IMG_URL = SPOTIFY_PLAYLIST_IMG_URL = YOUTUBE_IMG_URL

# ── Helpers ────────────────────────────────────────────────────────────────────
def time_to_seconds(time: str) -> int:
    try:
        factors = (1, 60, 3600, 86400)
        parts = list(reversed(str(time).split(":")))
        total = 0
        for i, x in enumerate(parts):
            mult = factors[i] if i < len(factors) else 86400 * (60 ** (i - 3))
            total += int(float(x)) * mult
        return total
    except Exception:
        return 0

DURATION_LIMIT = time_to_seconds(f"{DURATION_LIMIT_MIN}:00")

# ───── Bot Introduction Messages ───── #
AYU = ["💞", "🦋", "🔍", "🧪", "⚡️", "🔥", "🎩", "🌈", "🍷", "🥂", "🥃", "🕊️", "🪄", "💌", "🧨"]
AYUV = [
    "ʜᴇʟʟᴏ {0}, 🥀\n\n ɪᴛ's ᴍᴇ {1} !\n\n┏━━━━━━━━━━━━━━━━━⧫\n┠ ◆ sᴜᴘᴘᴏʀᴛɪɴɢ ᴘʟᴀᴛғᴏʀᴍs : ʏᴏᴜᴛᴜʙᴇ, sᴘᴏᴛɪғʏ,\n┠ ◆ ʀᴇssᴏ, ᴀᴘᴘʟᴇᴍᴜsɪᴄ , sᴏᴜɴᴅᴄʟᴏᴜᴅ ᴇᴛᴄ.\n┗━━━━━━━━━━━━━━━━━⧫\n┏━━━━━━━━━━━━━━━━━⧫\n┠ ➥ ᴜᴘᴛɪᴍᴇ : {2}\n┠ ➥ sᴇʀᴠᴇʀ sᴛᴏʀᴀɢᴇ : {3}\n┠ ➥ ᴄᴘᴜ ʟᴏᴀᴅ : {4}\n┠ ➥ ʀᴀᴍ ᴄᴏɴsᴜᴍᴘᴛɪᴏɴ : {5}\n┠ ➥ ᴜsᴇʀs : {6}\n┠ ➥ ᴄʜᴀᴛs : {7}\n┗━━━━━━━━━━━━━━━━━⧫\n\n🫧 ᴅᴇᴠᴇʟᴏᴘᴇʀ 🪽 ➪ <a href=\"https://t.me/ex_amrit\">ᴇx_ᴀᴍʀɪᴛ ✔︎</a>",
    "ʜɪɪ, {0} ~\n\n◆ ɪ'ᴍ ᴀ {1} ᴛᴇʟᴇɢʀᴀᴍ sᴛʀᴇᴀᴍɪɴɢ ʙᴏᴛ ᴡɪᴛʜ sᴏᴍᴇ ᴜsᴇғᴜʟ\n◆ ᴜʟᴛʀᴀ ғᴀsᴛ ᴠᴄ ᴘʟᴀʏᴇʀ ғᴇᴀᴛᴜʀᴇs.\n\n✨ ғᴇᴀᴛᴜʀᴇs ⚡️\n◆ ʙᴏᴛ ғᴏʀ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘs.\n◆ sᴜᴘᴇʀғᴀsᴛ ʟᴀɢ ғʀᴇᴇ ᴘʟᴀʏᴇʀ.\n◆ ʏᴏᴜ ᴄᴀɴ ᴘʟᴀʏ ᴍᴜsɪᴄ + ᴠɪᴅᴇᴏ.\n◆ ʟɪᴠᴇ sᴛʀᴇᴀᴍɪɴɢ.\n◆ ɴᴏ ᴘʀᴏᴍᴏ.\n◆ ʙᴇsᴛ sᴏᴜɴᴅ ǫᴜᴀʟɪᴛʏ.\n◆ 24×7 ʏᴏᴜ ᴄᴀɴ ᴘʟᴀʏ ᴍᴜsɪᴄ.\n◆ ᴀᴅᴅ ᴛʜɪs ʙᴏᴛ ɪɴ ʏᴏᴜʀ ɢʀᴏᴜᴘ ᴀɴᴅ ᴍᴀᴋᴇ ɪᴛ ᴀᴅᴍɪɴ ᴀɴᴅ ᴇɴᴊᴏʏ ᴍᴜsɪᴄ 🎵.\n\n┏━━━━━━━━━━━━━━━━━⧫\n┠ ◆ sᴜᴘᴘᴏʀᴛɪɴɢ ᴘʟᴀᴛғᴏʀᴍs : ʏᴏᴜᴛᴜʙᴇ, sᴘᴏᴛɪғʏ,\n┠ ◆ ʀᴇssᴏ, ᴀᴘᴘʟᴇᴍᴜsɪᴄ , sᴏᴜɴᴅᴄʟᴏᴜᴅ ᴇᴛᴄ.\n┗━━━━━━━━━━━━━━━━━⧫\n┏━━━━━━━━━━━━━━━━━⧫\n┠ ➥ ᴜᴘᴛɪᴍᴇ : {2}\n┠ ➥ sᴇʀᴠᴇʀ sᴛᴏʀᴀɢᴇ : {3}\n┠ ➥ ᴄᴘᴜ ʟᴏᴀᴅ : {4}\n┠ ➥ ʀᴀᴍ ᴄᴏɴsᴜᴍᴘᴛɪᴏɴ : {5}\n┠ ➥ ᴜsᴇʀs : {6}\n┠ ➥ ᴄʜᴀᴛs : {7}\n┗━━━━━━━━━━━━━━━━━⧫\n\n🫧 ᴅᴇᴠᴇʟᴏᴘᴇʀ 🪽 ➪ <a href=\"https://t.me/ex_amrit\">ᴇx_ᴀᴍʀɪᴛ ✔︎</a>",
]

# ── Runtime structures ─────────────────────────────────────────────────────────
BANNED_USERS = filters.user()
adminlist, lyrical, autoclean, confirmer = {}, {}, [], {}

# ── Minimal validation ─────────────────────────────────────────────────────────
if SUPPORT_CHANNEL and not re.match(r"^https?://", SUPPORT_CHANNEL):
    raise SystemExit("[ERROR] - Invalid SUPPORT_CHANNEL URL. Must start with https://")

if SUPPORT_CHAT and not re.match(r"^https?://", SUPPORT_CHAT):
    raise SystemExit("[ERROR] - Invalid SUPPORT_CHAT URL. Must start with https://")
