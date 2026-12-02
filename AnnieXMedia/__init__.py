# Authored By Certified Coders © 2025
import gc
import sys
import threading

if sys.platform.startswith("linux"):
    try:
        # Cap C-thread stack to 512 KiB (down from 8 MiB Linux default) and collect short-lived cycles earlier
        threading.stack_size(512 * 1024)
        gc.set_threshold(500, 10, 5)
    except Exception:
        pass
    try:
        import uvloop

        uvloop.install()
    except ImportError:
        pass

from AnnieXMedia.core.bot import MusicBotClient
from AnnieXMedia.core.dir import StorageManager
from AnnieXMedia.core.git import git
from AnnieXMedia.core.userbot import Userbot
from AnnieXMedia.misc import dbb, heroku

from .logging import LOGGER

StorageManager()
git()
dbb()
heroku()

app = MusicBotClient()
userbot = Userbot()


from .platforms import *

Apple = AppleAPI()
Carbon = CarbonAPI()
SoundCloud = SoundAPI()
Spotify = SpotifyAPI()
Resso = RessoAPI()
Telegram = TeleAPI()
YouTube = YouTubeAPI()
