# Authored By Certified Coders © 2025
"""Owner Zero-Touch Auto-Pilot Panel (20 Engines) & Categorized Inline Command Center."""
from __future__ import annotations

import contextlib
import html
import io
from typing import Any

from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController
from AnnieXMedia.core.self_heal import check_and_run_auto_update_now, get_health_snapshot
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.mongo.pretenderdb import check_pretender, impo_off, impo_on
from AnnieXMedia.mongo.welcomedb import is_on as is_welcome_on, set_state as set_welcome_state
from AnnieXMedia.plugins.tools.livecaption import (
    start_auto_live_caption_if_enabled,
    stop_live_caption,
)
from AnnieXMedia.utils.database import (
    add_off,
    add_on,
    autoend_off,
    autoend_on,
    autoplay_off,
    autoplay_on,
    autoupdate_off,
    autoupdate_on,
    enable_all_existing_chats_auto,
    get_global_auto_prefs,
    get_lang,
    is_active_chat,
    is_autoadmin_sync,
    is_autobackup,
    is_autocache,
    is_autodj,
    is_autoend,
    is_autoheal,
    is_autoimposter_default,
    is_autoleave,
    is_autolevel,
    is_autolyrics,
    is_autoplay,
    is_autoprefetch,
    is_autostorage,
    is_autotrim,
    is_autoupdate,
    is_autowelcome_default,
    is_clean_mode,
    is_clean_player,
    is_on_off,
    is_welcome_song,
    set_all_chat_auto,
    set_all_global_auto,
    set_autoadmin_sync,
    set_autobackup,
    set_autocache,
    set_autodj,
    set_autoheal,
    set_autoimposter_default,
    set_autoleave,
    set_autolevel,
    set_autolyrics,
    set_autoprefetch,
    set_autostorage,
    set_autotrim,
    set_autowelcome_default,
    set_clean_mode,
    set_clean_player,
    set_global_auto_pref,
    set_welcome_song,
)
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline.help import first_page as help_first_page
from AnnieXMedia.utils.inline.start import private_panel, start_panel
from config import BANNED_USERS, SUPPORT_CHAT
from strings import get_string
from strings.helpers import to_small_caps


# Complete categorized command directory — every registered bot trigger organized & explained.
COMMAND_CATEGORIES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "play": (
        "🎵 ᴘʟᴀʏ & ᴍᴜꜱɪᴄ",
        [
            ("/play · /vplay <ꜱᴏɴɢ|ᴜʀʟ>", "Stream audio or video in Voice Chat"),
            ("/playforce · /vplayforce", "Skip queue and force-play track immediately"),
            ("/cplay · /cvplay · /cplayforce · /cvplayforce", "Stream audio or video inside linked Channel VC"),
            ("/dedicate · /vdedicate · /cdedicate", "Dedicate a song card with custom note"),
            ("/confess · /secretplay · /crushsong", "Send an anonymous secret confession song"),
            ("/roulette · /croulette · /mysteryplay", "Mystery blind-guess song roulette (+XP)"),
            ("/findsong · /identify · /voiceplay", "Identify a song by voice, audio, or lyrics"),
            ("/playmode · /mode", "Configure search, admin & direct play mode"),
            ("/lyrics · /lyric", "Fetch song lyrics by query or playing track"),
            ("/song · /dl", "Download MP3 audio or MP4 video file"),
            ("/artist · /singer", "Search top tracks & info by artist name"),
        ],
    ),
    "radio": (
        "📻 ʀᴀᴅɪᴏ, ʟɪʙʀᴀʀʏ & ᴅɴᴀ",
        [
            ("/radio · /vibes [ᴍᴏᴏᴅ]", "Start 24/7 genre radio station in VC"),
            ("/autoplay · /smartradio [ᴏɴ|ᴏꜰꜰ]", "Toggle AI endless radio when queue ends"),
            ("/save · /bookmark · /csave", "Save currently playing track to favorites"),
            ("/favs · /saved", "View and queue your personal saved tracks"),
            ("/importplaylist · /saveplaylist <ᴜʀʟ>", "Import Spotify, YouTube or Apple playlist"),
            ("/playplaylist · /mylist", "Browse and stream saved personal playlists"),
            ("/gadd · /groupadd", "Add playing/searched track to Group Playlist"),
            ("/gplaylist · /groupplaylist · /gplay", "View or play Group collaborative playlist"),
            ("/gremove · /groupremove", "Remove a track from Group collaborative playlist"),
            ("/similar · /morelikethis · /csimilar [1-5]", "Auto-queue 1-5 tracks similar to current song"),
            ("/toptracks · /charts · /topsongs", "View group & global most-played chart"),
            ("/vibe · /like", "Like current song to boost group charts & vibe"),
            ("/wrapped · /mywrapped", "Generate your personal Listening Wrapped card"),
            ("/musicdna · /aura · /myaura", "Reveal your glowing Music DNA & taste aura"),
            ("/npcard · /storycard", "Render shareable Now-Playing visual story card"),
        ],
    ),
    "vcfx": (
        "🎛️ ᴠᴄ & ꜱᴛᴜᴅɪᴏ ꜰx",
        [
            ("/pause · /cpause · /resume · /cresume", "Pause or resume VC playback in group or channel"),
            ("/skip · /next · /cskip · /cnext", "Skip current song immediately"),
            ("/voteskip · /cvoteskip", "Start democratic listener skip poll"),
            ("/stop · /end · /cstop · /cend", "Stop Voice Chat playback and clear queue"),
            ("/seek · /seekback · /cseek · /cseekback <ꜱ>", "Jump forward or rewind playback in seconds"),
            ("/volume · /vol · /cvolume · /cvol <10-200>", "Adjust stream audio volume (10 to 200)"),
            ("/speed · /cspeed · /slow · /cslow · /playback · /cplayback", "Speed up, slow down, or pick 0.5x-2.0x presets"),
            ("/bass · /cbass · /8d · /c8d · /lofi · /clofi", "Apply Bass Boost, 8D Spatial, or Lo-Fi FX"),
            ("/vocal · /vocaloff · /cvocal · /karaoke · /ckaraoke", "Boost vocals or strip lead voice for Karaoke"),
            ("/concert · /cconcert · /chipmunk · /cchipmunk · /vaporwave · /cvaporwave", "Apply Concert Arena, Chipmunk or Vaporwave FX"),
            ("/slowed · /cslowed · /nightcore · /cnightcore · /normal · /resetfx · /cnormal", "Apply Slowed+Reverb, Nightcore, or reset FX"),
            ("/vquality · /cvquality [ᴀᴜᴛᴏ|480ᴘ|720ᴘ]", "Switch video stream resolution quality"),
            ("/247 · /c247 [ᴏɴ|ᴏꜰꜰ]", "Keep assistant connected 24/7 with ambient stream"),
            ("/sleeptimer · /stimer · /autostop · /csleeptimer · /cstimer · /cautostop", "Schedule automatic VC stop timer"),
            ("/livecaption · /clivecaption · /lrc", "Start/stop synced scrolling lyric captions in chat"),
            ("/clip · /ringtone · /cclip [ᴍᴍ:ꜱꜱ] [ꜱ]", "Cut and send an MP3 ringtone from playing track"),
        ],
    ),
    "queue": (
        "⏭️ ǫᴜᴇᴜᴇ & ᴀᴜᴛᴏ-ᴅᴊ",
        [
            ("/queue · /cqueue · /playing · /cplaying", "View upcoming playlist & elapsed track progress"),
            ("/player · /cplayer", "Open interactive Now-Playing inline control card"),
            ("/playnext · /vplaynext · /cplaynext · /cvplaynext", "Insert requested song at #1 up-next slot"),
            ("/remove · /cremove · /qdel <#>", "Remove a queued song by index or 'last'"),
            ("/move · /cmove <ꜰʀᴏᴍ> <ᴛᴏ>", "Move a queued song to a new position"),
            ("/jump · /cjump <#>", "Jump directly to queued track #N"),
            ("/shuffle · /cshuffle", "Randomize the upcoming VC queue order"),
            ("/loop · /cloop [1-10|ᴏɴ|ᴏꜰꜰ]", "Repeat the current track 1-10 times"),
            ("/channelplay [ᴄʜᴀɴɴᴇʟ|ᴅɪꜱᴀʙʟᴇ]", "Link or unlink a broadcast channel for VC play"),
            ("/fairqueue · /cfairqueue [1-10|0]", "Limit queued songs per user to keep queue fair"),
            ("/requestmode · /crequestmode · /djmode", "Require admin approval for non-admin song requests"),
            ("/autolevel · /normalize · /cautolevel", "Balance quiet & loud audio dynamically in VC"),
            ("/autotrim · /silencetrim · /cautotrim", "Trim dead silence at song start automatically"),
            ("/autodj · /djvoice [ᴏɴ|ᴏꜰꜰ]", "Enable AI DJ voice shoutouts every few tracks"),
            ("/autolyrics · /cautolyrics [ᴏɴ|ᴏꜰꜰ]", "Auto-show synced live lyrics when VC songs start"),
            ("/cleanmode · /cleanfilter [ᴏɴ|ᴏꜰꜰ]", "Block earrape, 2+ hour loops & spam tracks"),
            ("/cleanplayer · /singlecard [ᴏɴ|ᴏꜰꜰ]", "Auto-delete old player cards to keep chat tidy"),
            ("/welcomesong · /welcomevc [ᴏɴ|ᴏꜰꜰ]", "Greet new joiners when Voice Chat is live"),
            ("/blockword · /blockartist · /unblockword", "Block specific keywords or artists per group"),
        ],
    ),
    "social": (
        "🧬 ꜱᴏᴄɪᴀʟ, ꜰᴏᴄᴜꜱ & ᴛʀɪᴠɪᴀ",
        [
            ("/quiz · /musicquiz [ᴘᴀᴄᴋ|ʀᴏᴜɴᴅꜱ|ꜱᴛᴏᴘ]", "Play multi-round interactive music quiz (+XP)"),
            ("/lyricquiz · /finishlyric", "Play finish-the-lyric trivia round in group"),
            ("/songbattle · /battle <ᴀ> vs <ʙ>", "Start live vote battle for the next queued song"),
            ("/twin · /compatibility · /musictwin", "Check taste compatibility % with replied user"),
            ("/djboard · /halloffame", "View group's top DJs, quiz champs & XP leaderboard"),
            ("/quests · /dailyquests", "View daily music & arcade missions for XP & titles"),
            ("/ambient · /focusmusic [ᴍᴏᴏᴅ]", "Stream rain, lo-fi, or white-noise focus loop"),
            ("/pomodoro · /study [ᴍɪɴ]", "Start Pomodoro study timer synced with focus music"),
            ("/partytime · /parties · /cancelparty", "Sync simultaneous playback across linked groups"),
            ("/partylink · /unpartylink", "Link or unlink your group to a Watch Party room"),
        ],
    ),
    "arcade": (
        "🎮 ᴀʀᴄᴀᴅᴇ & ɢᴀᴍᴇꜱ",
        [
            ("/app · /webapp · /miniapp", "Open Velvet Aurora Telegram Mini App player"),
            ("/game · /arcade", "Launch 13-in-1 Neon Arcade game launcher"),
            ("/challenge · /arcadebattle [ɢᴀᴍᴇ]", "Start multiplayer arcade battle card in group"),
            ("/chess · /ludo · /ttt · /tictactoe", "Play Chess, Ludo, or Tic-Tac-Toe"),
            ("/shooter · /tetris · /stack · /wordle", "Play Neon Shooter, Tetris, Stack Tower or Wordle"),
            ("/rps [ʀᴇᴘʟʏ]", "Challenge a friend to Rock-Paper-Scissors"),
            ("/wordchain · /antakshari · /stopwordchain", "Start or stop group Antakshari / Word Chain game"),
            ("/dice · /dart · /basket · /ball · /football · /jackpot", "Roll Telegram animated dice, dart, sports & slots"),
            ("/truth · /dare · /bored", "Get party Truth/Dare prompts or boredom ideas"),
            ("/couple · /love · /wish · /cute", "Pick daily couple match, love check & wish meter"),
        ],
    ),
    "masti": (
        "😂 ᴍᴀꜱᴛɪ & ᴀɴɪᴍᴇ ɢɪꜰꜱ",
        [
            ("/cutie · /hot · /sexy · /horny", "Send fun percentage card with animated GIF"),
            ("/gay · /lesbian · /boob · /cock", "Send playful percentage meter card to user"),
            ("/waifu · /meme", "Fetch random anime waifu image or Reddit meme"),
            ("/hug · /kiss · /slap · /pat · /punch", "Send anime interaction GIF (reply to target)"),
            ("/bite · /cuddle · /wink · /poke · /tickle", "Send playful affection or poke anime GIF"),
            ("/dance · /blush · /smug · /yeet · /happy", "Express anime mood reaction GIF in chat"),
            ("/baka · /stare · /wave · /shrug · /sleep · /lurk", "React with classic anime gesture GIFs"),
            ("/highfive · /shoot · /nod · /nope · /feed", "Send interactive team or reaction anime GIF"),
            ("/nom · /yawn · /facepalm · /think · /peck · /smile", "Send Neko expression & gesture reaction GIF"),
        ],
    ),
    "admin": (
        "🛡️ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴ & ᴍᴏᴅ",
        [
            ("/auth · /unauth · /authlist · /authusers", "Authorize non-admins to control VC playback"),
            ("/settings · /setting · /admincache · /reload · /refresh · /reboot", "Open chat settings or refresh group admin cache"),
            ("/promote · /fullpromote · /demote · /tempadmin", "Promote, full-promote, demote, or temp-admin user"),
            ("/ban · /unban · /tban · /dban · /sban", "Ban, unban, temp-ban, delete+ban, or silent-ban"),
            ("/kick · /kickme · /mute · /unmute · /tmute", "Kick, self-kick, mute, unmute, or timed-mute"),
            ("/purge · /spurge · /del · /deleteall", "Delete replied range, single message, or all chat msgs"),
            ("/kickall · /banall · /unbanall · /muteall · /unmuteall · /unpinall", "Owner mass-moderation actions with confirmation"),
            ("/pin · /unpin · /settitle · /setdescription · /setdiscription", "Pin/unpin messages & edit group title/bio"),
            ("/setphoto · /removephoto · /welcome · /zombies · /imposter", "Group PFP, welcome banners, zombies & name watcher"),
            ("/utag · /all · /mention · /cancel · /ustop", "Batch-tag members or cancel running mention loop"),
            ("/tagall · /gmtag · /gntag · /hitag · /lifetag · /shayari", "Fun themed morning/night/shayari mention loops"),
            ("/tagstop · /tagoff · /gmstop · /gnstop · /histop · /lifestop · /shayarioff", "Immediately stop any active fun tagger loop"),
            ("/admins · /staff · /bots · /givelink", "Show admin/bot roster or generate group invite link"),
            ("/lang · /setlang · /language", "Switch bot response language for chat"),
            ("/userbotjoin · /assistantjoin · /userbotleave", "Invite or remove music assistant from group"),
            ("/vcinfo · /vcmembers · /user · /groupdata", "Inspect VC listeners, export members & group stats"),
            ("/id · /info · /userinfo · /whois · /sg", "View Telegram IDs, user profile & SangMata names"),
        ],
    ),
    "tools": (
        "🧰 ᴛᴏᴏʟꜱ, ᴀɪ & ʟᴏᴏᴋᴜᴘ",
        [
            ("/start · /help · /commands · /allcmds · /ping · /stats · /gstats · /dbstats · /repo · /bug", "Start screen, help menu, command hub, ping & stats"),
            ("/tts · /voices · /voiceall · /extract", "Text-to-speech AI voices & extract MP3 from video"),
            ("/getdraw · /upscale · /rmbg", "Generate AI art, upscale image or remove background"),
            ("/write · /day · /qr · /q", "Handwriting sheet, calendar day, QR code & Quotly"),
            ("/kang · /packkang · /mmf · /tiny · /stickerid · /stid · /stdl", "Steal/clone sticker packs, add meme text & download"),
            ("/font · /fonts · /encode · /decode · /genpw · /genpassword", "Stylish fonts, hex encode/decode & strong passwords"),
            ("/tr · /short · /unshort · /tgm · /tgt · /telegraph · /webdl · /phone", "Translate, URL tools, Telegraph upload & HTML fetch"),
            ("/github · /git · /allrepo · /pypi", "Inspect GitHub profiles, repos & PyPI package stats"),
            ("/anime · /movie · /weather · /ip · /domain · /mongochk", "Anime/Movie search, weather, Geo-IP, WHOIS & Mongo check"),
        ],
    ),
    "owner": (
        "👑 ᴏᴡɴᴇʀ & ᴀᴜᴛᴏ-ꜱʏꜱᴛᴇᴍ",
        [
            ("/auto · /autopilot · /allcmds", "Open Owner Auto-Pilot panel & command center"),
            ("/autoend · /autoupdate", "Toggle auto-leave empty VC & idle git auto-updater"),
            ("/selfheal · /heal · /cachestats · /storage · /cleanstorage", "Self-healing watchdog, RAM/disk telemetry & cleanup"),
            ("/logger · /maintenance · /setmenubutton", "Toggle play logger, maintenance mode & Mini App menu"),
            ("/activevc · /activevoice · /vc · /activev · /activevideo · /avc · /ac · /av", "List and count all active audio & video calls"),
            ("/link · /invitelink <ᴄʜᴀᴛ_ɪᴅ>", "Fetch invite link for any served group"),
            ("/addsudo · /delsudo · /rmsudo · /sudolist · /listsudo · /sudoers · /delallsudo", "Add, remove, list or clear Sudo administrators"),
            ("/gban · /globalban · /ungban · /gbannedusers · /gbanlist", "Globally ban/unban abusive users across all chats"),
            ("/block · /unblock · /blocked · /blockedusers · /blusers", "Block or unblock users from all bot commands"),
            ("/blchat · /blacklistchat · /whitelistchat · /unblacklistchat · /unblchat · /blchats · /blacklistedchats", "Blacklist/whitelist groups from bot access"),
            ("/broadcast · /post · /botschk · /leavegroup · .leaveall", "Global broadcast, copy post, check bots & leave idle chats"),
            ("/backup · /restore · /setcookies · /cookiestatus · /clearcookies", "Backup/restore MongoDB ZIP & update YouTube cookies"),
            ("/getlog · /logs · /getlogs · /update · /gitpull · /restart", "Fetch bot runtime logs, pull updates & restart bot"),
            ("/speedtest · /spt · /eval · /sh", "Run network speedtest, Python eval & shell commands"),
        ],
    ),
}

_CAT_ORDER = ("play", "radio", "vcfx", "queue", "social", "arcade", "masti", "admin", "tools", "owner")
_PAGE_SIZE = 7


def _badge(val: bool) -> str:
    return "✅" if val else "⛔"


def _total_command_triggers() -> int:
    seen: set[str] = set()
    for _, items in COMMAND_CATEGORIES.values():
        for sig, _desc in items:
            for tok in sig.split():
                if tok.startswith(("/", ".")):
                    seen.add(tok.lower())
    return len(seen)


async def _collect_status(chat_id: int) -> dict[str, Any]:
    is_group = chat_id < 0
    snap = get_health_snapshot()
    gprefs = await get_global_auto_prefs()
    return {
        "is_group": is_group,
        # Playback & Group (10)
        "autoplay": await is_autoplay(chat_id) if is_group else bool(gprefs.get("autoplay", True)),
        "autolevel": await is_autolevel(chat_id) if is_group else bool(gprefs.get("autolevel", True)),
        "autotrim": await is_autotrim(chat_id) if is_group else bool(gprefs.get("autotrim", True)),
        "clean_mode": await is_clean_mode(chat_id) if is_group else bool(gprefs.get("clean_mode", True)),
        "clean_player": await is_clean_player(chat_id) if is_group else bool(gprefs.get("clean_player", True)),
        "autodj": await is_autodj(chat_id) if is_group else bool(gprefs.get("autodj", True)),
        "autolyrics": await is_autolyrics(chat_id) if is_group else bool(gprefs.get("autolyrics", True)),
        "welcome_song": await is_welcome_song(chat_id) if is_group else bool(gprefs.get("welcome_song", True)),
        "autowelcome": await is_welcome_on(chat_id) if is_group else bool(gprefs.get("autowelcome", True)),
        "autoimposter": await check_pretender(chat_id) if is_group else bool(gprefs.get("autoimposter", True)),
        # System & Performance Engines (10)
        "autoend": await is_autoend(),
        "autoleave": await is_autoleave(),
        "autoprefetch": await is_autoprefetch(),
        "autocache": await is_autocache(),
        "autoheal": await is_autoheal(),
        "autostorage": await is_autostorage(),
        "autobackup": await is_autobackup(),
        "autoupdate": await is_autoupdate(),
        "autoadmin": await is_autoadmin_sync(),
        "logger": await is_on_off(2),
        "heals": int(snap.get("heals", 0)),
    }


def _active_auto_count(status: dict[str, Any]) -> int:
    keys = (
        "autoplay", "autolevel", "autotrim", "clean_mode", "clean_player",
        "autodj", "autolyrics", "welcome_song", "autowelcome", "autoimposter",
        "autoend", "autoleave", "autoprefetch", "autocache", "autoheal",
        "autostorage", "autobackup", "autoupdate", "autoadmin", "logger",
    )
    return sum(1 for k in keys if status.get(k))


def _render_dashboard_html(status: dict[str, Any], chat_title: str, page: int = 0) -> str:
    scope = (
        f"ɢʀᴏᴜᴘ ({html.escape(to_small_caps(chat_title or 'chat', keep_commands=False))})"
        if status["is_group"]
        else "ɢʟᴏʙᴀʟ / ᴘᴍ ꜱᴄᴏᴘᴇ"
    )
    total_cmds = _total_command_triggers()
    active_cnt = _active_auto_count(status)
    header = (
        f"🎛️ <b>ᴀɴɴɪᴇ ᴢᴇʀᴏ-ᴛᴏᴜᴄʜ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ</b>  [<code>{page + 1}/2</code>]\n"
        f"• <b>ꜱᴄᴏᴘᴇ :</b> <code>{scope}</code> · <b>ᴀᴄᴛɪᴠᴇ :</b> <code>{active_cnt}/20</code> · <b>ᴄᴍᴅꜱ :</b> <code>{total_cmds}</code>\n\n"
    )
    if page == 0:
        body = (
            "<b>🎵 ᴍᴜꜱɪᴄ &amp; ɢʀᴏᴜᴘ ᴀᴜᴛᴏᴍᴀᴛɪᴏɴ (1/2)</b>\n"
            f"• {_badge(status['autoplay'])} <code>ᴀᴜᴛᴏᴘʟᴀʏ</code> · "
            f"{_badge(status['autodj'])} <code>ᴀᴜᴛᴏᴅᴊ</code> · "
            f"{_badge(status['autolyrics'])} <code>ᴀᴜᴛᴏʟʀᴄ</code>\n"
            f"• {_badge(status['autolevel'])} <code>ʟᴇᴠᴇʟᴇʀ</code> · "
            f"{_badge(status['autotrim'])} <code>ꜱɪʟᴇɴᴄᴇ</code> · "
            f"{_badge(status['clean_mode'])} <code>ꜰɪʟᴛᴇʀ</code>\n"
            f"• {_badge(status['clean_player'])} <code>1-ᴄᴀʀᴅ</code> · "
            f"{_badge(status['welcome_song'])} <code>ɢʀᴇᴇᴛᴠᴄ</code> · "
            f"{_badge(status['autowelcome'])} <code>ᴡᴇʟᴄᴏᴍᴇ</code> · "
            f"{_badge(status['autoimposter'])} <code>ɪᴍᴘᴏꜱᴛᴇʀ</code>\n\n"
            "💡 <i>ᴛᴀᴘ ⚡ ᴀʟʟ 20 ᴀᴜᴛᴏ ᴏɴ ᴛᴏ ʀᴜɴ ᴇᴠᴇʀʏᴛʜɪɴɢ ᴡɪᴛʜᴏᴜᴛ ᴍᴀɴᴜᴀʟ ᴄᴏɴᴛʀᴏʟꜱ, ᴏʀ ꜱᴡɪᴛᴄʜ ᴛᴏ 🚀 ꜱʏꜱᴛᴇᴍ ᴇɴɢɪɴᴇꜱ (2/2).</i>"
        )
    else:
        body = (
            "<b>🚀 ꜱʏꜱᴛᴇᴍ &amp; ᴘᴇʀꜰᴏʀᴍᴀɴᴄᴇ ᴇɴɢɪɴᴇꜱ (2/2)</b>\n"
            f"• {_badge(status['autoend'])} <code>ᴀᴜᴛᴏᴇɴᴅ</code> · "
            f"{_badge(status['autoleave'])} <code>ᴀᴜᴛᴏʟᴇᴀᴠᴇ</code> · "
            f"{_badge(status['autoprefetch'])} <code>ᴘʀᴇꜰᴇᴛᴄʜ</code>\n"
            f"• {_badge(status['autocache'])} <code>ᴛɢ-ᴄᴀᴄʜᴇ</code> · "
            f"{_badge(status['autoheal'])} <code>ꜱᴇʟꜰ-ʜᴇᴀʟ</code> ({status['heals']}) · "
            f"{_badge(status['autostorage'])} <code>ᴅɪꜱᴋ-ᴄʟᴇᴀɴ</code>\n"
            f"• {_badge(status['autobackup'])} <code>ᴀᴜᴛᴏ-ʙᴀᴄᴋᴜᴘ</code> · "
            f"{_badge(status['autoupdate'])} <code>ᴀᴜᴛᴏ-ᴜᴘᴅ</code> · "
            f"{_badge(status['autoadmin'])} <code>ᴀᴅᴍɪɴ-ꜱʏɴᴄ</code> · "
            f"{_badge(status['logger'])} <code>ʟᴏɢɢᴇʀ</code>\n\n"
            "⚡ <i>ᴘʀᴇꜰᴇᴛᴄʜ + ᴛɢ-ᴄᴀᴄʜᴇ + ᴀᴅᴍɪɴ-ꜱʏɴᴄ + ꜱᴇʟꜰ-ʜᴇᴀʟ + ᴀᴜᴛᴏ-ʙᴀᴄᴋᴜᴘ ɢɪᴠᴇ ᴍᴀxɪᴍᴜᴍ ꜱᴘᴇᴇᴅ ᴡɪᴛʜ ᴢᴇʀᴏ ᴍᴀɴᴜᴀʟ ᴡᴏʀᴋ.</i>"
        )
    return header + body


def _dashboard_markup(status: dict[str, Any], page: int = 0) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("⚡ ᴀʟʟ 20 ᴀᴜᴛᴏ ᴏɴ", callback_data=f"auto_panel|allon|{page}"),
            InlineKeyboardButton("⏸ ᴀʟʟ 20 ᴀᴜᴛᴏ ᴏꜰꜰ", callback_data=f"auto_panel|alloff|{page}"),
        ],
        [
            InlineKeyboardButton("🌐 ꜱʏɴᴄ ᴀʟʟ ɢʀᴏᴜᴘꜱ", callback_data=f"auto_panel|allchats|{page}"),
            InlineKeyboardButton(f"📚 ᴀʟʟ ᴄᴍᴅꜱ ({_total_command_triggers()})", callback_data="auto_panel|hub|auto"),
        ],
    ]
    if page == 0:
        rows.extend(
            [
                [
                    InlineKeyboardButton(f"{_badge(status['autoplay'])} ᴀᴜᴛᴏᴘʟᴀʏ", callback_data="auto_panel|tog|autoplay|0"),
                    InlineKeyboardButton(f"{_badge(status['autodj'])} ᴀᴜᴛᴏᴅᴊ", callback_data="auto_panel|tog|autodj|0"),
                    InlineKeyboardButton(f"{_badge(status['autolyrics'])} ᴀᴜᴛᴏʟʀᴄ", callback_data="auto_panel|tog|autolyrics|0"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autolevel'])} ʟᴇᴠᴇʟᴇʀ", callback_data="auto_panel|tog|autolevel|0"),
                    InlineKeyboardButton(f"{_badge(status['autotrim'])} ꜱɪʟᴇɴᴄᴇ", callback_data="auto_panel|tog|autotrim|0"),
                    InlineKeyboardButton(f"{_badge(status['clean_mode'])} ꜰɪʟᴛᴇʀ", callback_data="auto_panel|tog|cleanmode|0"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['clean_player'])} 1-ᴄᴀʀᴅ", callback_data="auto_panel|tog|cleanplayer|0"),
                    InlineKeyboardButton(f"{_badge(status['welcome_song'])} ɢʀᴇᴇᴛᴠᴄ", callback_data="auto_panel|tog|welcomesong|0"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autowelcome'])} ᴡᴇʟᴄᴏᴍᴇ", callback_data="auto_panel|tog|autowelcome|0"),
                    InlineKeyboardButton(f"{_badge(status['autoimposter'])} ɪᴍᴘᴏꜱᴛᴇʀ", callback_data="auto_panel|tog|autoimposter|0"),
                ],
                [
                    InlineKeyboardButton("🚀 ꜱʏꜱᴛᴇᴍ ᴇɴɢɪɴᴇꜱ ➡️", callback_data="auto_panel|home|1"),
                    InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|to_start|0"),
                    InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"),
                ],
            ]
        )
    else:
        rows.extend(
            [
                [
                    InlineKeyboardButton(f"{_badge(status['autoend'])} ᴀᴜᴛᴏᴇɴᴅ", callback_data="auto_panel|tog|autoend|1"),
                    InlineKeyboardButton(f"{_badge(status['autoleave'])} ᴀᴜᴛᴏʟᴇᴀᴠᴇ", callback_data="auto_panel|tog|autoleave|1"),
                    InlineKeyboardButton(f"{_badge(status['autoprefetch'])} ᴘʀᴇꜰᴇᴛᴄʜ", callback_data="auto_panel|tog|autoprefetch|1"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autocache'])} ᴛɢ-ᴄᴀᴄʜᴇ", callback_data="auto_panel|tog|autocache|1"),
                    InlineKeyboardButton(f"{_badge(status['autoheal'])} ꜱᴇʟꜰ-ʜᴇᴀʟ", callback_data="auto_panel|tog|autoheal|1"),
                    InlineKeyboardButton(f"{_badge(status['autostorage'])} ᴅɪꜱᴋ-ᴄʟᴇᴀɴ", callback_data="auto_panel|tog|autostorage|1"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autobackup'])} ʙᴀᴄᴋᴜᴘ", callback_data="auto_panel|tog|autobackup|1"),
                    InlineKeyboardButton(f"{_badge(status['autoupdate'])} ᴀᴜᴛᴏ-ᴜᴘᴅ", callback_data="auto_panel|tog|autoupdate|1"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autoadmin'])} ᴀᴅᴍɪɴ-ꜱʏɴᴄ", callback_data="auto_panel|tog|autoadmin|1"),
                    InlineKeyboardButton(f"{_badge(status['logger'])} ʟᴏɢɢᴇʀ", callback_data="auto_panel|tog|logger|1"),
                ],
                [
                    InlineKeyboardButton("🔄 ᴜᴘᴅᴀᴛᴇ ɴᴏᴡ", callback_data="auto_panel|updnow|1"),
                    InlineKeyboardButton("📄 ᴇxᴘᴏʀᴛ .ᴛxᴛ", callback_data="auto_panel|export|0"),
                ],
                [
                    InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|home|0"),
                    InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"),
                ],
            ]
        )
    return InlineKeyboardMarkup(rows)


def _render_hub_html() -> str:
    total = _total_command_triggers()
    lines = [
        f"📚 <b>ᴀɴɴɪᴇ ɪɴʟɪɴᴇ ᴄᴏᴍᴍᴀɴᴅ ᴄᴇɴᴛᴇʀ</b> (<code>{total} ᴛʀɪɢɢᴇʀꜱ</code>)\n",
        "<i>ᴛᴀᴘ ᴀɴʏ ᴄᴀᴛᴇɢᴏʀʏ ʙᴜᴛᴛᴏɴ ʙᴇʟᴏᴡ ꜰᴏʀ ᴏʀɢᴀɴɪᴢᴇᴅ ᴄᴏᴍᴍᴀɴᴅꜱ, ᴀʟɪᴀꜱᴇꜱ &amp; ꜰᴜʟʟ ᴇxᴘʟᴀɴᴀᴛɪᴏɴꜱ :</i>\n",
    ]
    for key in _CAT_ORDER:
        title, items = COMMAND_CATEGORIES[key]
        lines.append(f"• <b>{title}</b> — <code>{len(items)}</code> ɢʀᴏᴜᴘꜱ")
    return "\n".join(lines)


def _back_cb_for_origin(origin: str) -> str:
    if origin == "help":
        return "help_back_1"
    if origin == "auto":
        return "auto_panel|home|0"
    return "auto_panel|to_start|0"


def _hub_markup(origin: str = "auto") -> InlineKeyboardMarkup:
    org = origin if origin in ("auto", "help", "cmd", "start") else "auto"
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(_CAT_ORDER), 2):
        row = []
        for key in _CAT_ORDER[i : i + 2]:
            row.append(
                InlineKeyboardButton(
                    COMMAND_CATEGORIES[key][0],
                    callback_data=f"auto_panel|cat|{key}|0|{org}",
                )
            )
        rows.append(row)
    rows.append(
        [
            InlineKeyboardButton("🎛️ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ", callback_data="auto_panel|home|0"),
            InlineKeyboardButton("📄 ᴇxᴘᴏʀᴛ .ᴛxᴛ", callback_data="auto_panel|export|0"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data=_back_cb_for_origin(org)),
            InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def _render_category_page(cat_key: str, page: int, origin: str = "auto") -> tuple[str, InlineKeyboardMarkup]:
    key = cat_key if cat_key in COMMAND_CATEGORIES else _CAT_ORDER[0]
    org = origin if origin in ("auto", "help", "cmd", "start") else "auto"
    title, items = COMMAND_CATEGORIES[key]
    total_pages = max(1, (len(items) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page_idx = max(0, min(total_pages - 1, page))
    chunk = items[page_idx * _PAGE_SIZE : (page_idx + 1) * _PAGE_SIZE]

    lines = [
        f"<b><u>{title}</u></b>  [<code>{page_idx + 1}/{total_pages}</code>]\n"
    ]
    for sig, desc in chunk:
        sc_sig = html.escape(to_small_caps(sig))
        sc_desc = html.escape(to_small_caps(desc))
        lines.append(f"• {sc_sig}\n  └ <i>{sc_desc}</i>")
    lines.append("\n<i>ᴛᴀᴘ ◀️ / ▶️ ᴛᴏ ʙʀᴏᴡꜱᴇ, ᴏʀ 🔙 ʙᴀᴄᴋ ᴛᴏ ᴄᴀᴛᴇɢᴏʀɪᴇꜱ.</i>")

    rows: list[list[InlineKeyboardButton]] = []
    if total_pages > 1:
        prev_p = (page_idx - 1) % total_pages
        next_p = (page_idx + 1) % total_pages
        rows.append(
            [
                InlineKeyboardButton("◀️ ᴘʀᴇᴠ", callback_data=f"auto_panel|cat|{key}|{prev_p}|{org}"),
                InlineKeyboardButton(f"📄 {page_idx + 1}/{total_pages}", callback_data=f"auto_panel|cat|{key}|{page_idx}|{org}"),
                InlineKeyboardButton("ɴᴇxᴛ ▶️", callback_data=f"auto_panel|cat|{key}|{next_p}|{org}"),
            ]
        )

    cat_pos = _CAT_ORDER.index(key)
    prev_cat = _CAT_ORDER[(cat_pos - 1) % len(_CAT_ORDER)]
    next_cat = _CAT_ORDER[(cat_pos + 1) % len(_CAT_ORDER)]
    rows.append(
        [
            InlineKeyboardButton(f"⬅ {COMMAND_CATEGORIES[prev_cat][0]}", callback_data=f"auto_panel|cat|{prev_cat}|0|{org}"),
            InlineKeyboardButton(f"{COMMAND_CATEGORIES[next_cat][0]} ➡", callback_data=f"auto_panel|cat|{next_cat}|0|{org}"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data=f"auto_panel|hub|{org}"),
            InlineKeyboardButton("🎛️ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ", callback_data="auto_panel|home|0"),
            InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"),
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _build_export_txt() -> str:
    out = [f"ANNIE X MUSIC — COMPLETE COMMAND DIRECTORY ({_total_command_triggers()} TRIGGERS)", "=" * 72, ""]
    for key in _CAT_ORDER:
        title, items = COMMAND_CATEGORIES[key]
        out.append(f"[{title}]")
        for sig, desc in items:
            out.append(f"  {sig}\n      -> {desc}")
        out.append("")
    return "\n".join(out)


async def _apply_global_or_chat_toggle(chat_id: int, key: str) -> tuple[bool, str]:
    is_group = chat_id < 0
    sys_handlers = {
        "autoend": (is_autoend, lambda v: autoend_on() if v else autoend_off(), "ᴀᴜᴛᴏᴇɴᴅ"),
        "autoupdate": (is_autoupdate, lambda v: autoupdate_on() if v else autoupdate_off(), "ᴀᴜᴛᴏ-ᴜᴘᴅ"),
        "logger": (lambda: is_on_off(2), lambda v: add_on(2) if v else add_off(2), "ʟᴏɢɢᴇʀ"),
        "autoleave": (is_autoleave, set_autoleave, "ᴀᴜᴛᴏʟᴇᴀᴠᴇ"),
        "autoprefetch": (is_autoprefetch, set_autoprefetch, "ᴘʀᴇꜰᴇᴛᴄʜ"),
        "autocache": (is_autocache, set_autocache, "ᴛɢ-ᴄᴀᴄʜᴇ"),
        "autoheal": (is_autoheal, set_autoheal, "ꜱᴇʟꜰ-ʜᴇᴀʟ"),
        "autostorage": (is_autostorage, set_autostorage, "ᴅɪꜱᴋ-ᴄʟᴇᴀɴ"),
        "autobackup": (is_autobackup, set_autobackup, "ᴀᴜᴛᴏ-ʙᴀᴄᴋᴜᴘ"),
        "autoadmin": (is_autoadmin_sync, set_autoadmin_sync, "ᴀᴅᴍɪɴ-ꜱʏɴᴄ"),
    }
    if key in sys_handlers:
        getter, setter, label = sys_handlers[key]
        nv = not await getter()
        await setter(nv)
        return nv, f"{_badge(nv)} {label}: {'ᴏɴ' if nv else 'ᴏꜰꜰ'}"

    db_field_map = {
        "autoplay": "autoplay",
        "autolevel": "autolevel",
        "autotrim": "autotrim",
        "cleanmode": "clean_mode",
        "cleanplayer": "clean_player",
        "autodj": "autodj",
        "welcomesong": "welcome_song",
        "autolyrics": "autolyrics",
        "autowelcome": "autowelcome",
        "autoimposter": "autoimposter",
    }
    if key not in db_field_map:
        return False, "❓ ᴜɴᴋɴᴏᴡɴ ᴋᴇʏ"

    if not is_group:
        gprefs = await get_global_auto_prefs()
        cur = bool(gprefs.get(db_field_map[key], True))
        nv = not cur
        await set_global_auto_pref(db_field_map[key], nv)
        return nv, f"{_badge(nv)} ɢʟᴏʙᴀʟ {key}: {'ᴏɴ' if nv else 'ᴏꜰꜰ'}"

    if key == "autoplay":
        nv = not await is_autoplay(chat_id)
        await (autoplay_on(chat_id) if nv else autoplay_off(chat_id))
    elif key == "autolevel":
        nv = not await is_autolevel(chat_id)
        await set_autolevel(chat_id, nv)
        with contextlib.suppress(Exception):
            await StreamController.apply_audio_settings(chat_id, autolevel=nv)
    elif key == "autotrim":
        nv = not await is_autotrim(chat_id)
        await set_autotrim(chat_id, nv)
        with contextlib.suppress(Exception):
            await StreamController.apply_audio_settings(chat_id, trim=nv)
    elif key == "cleanmode":
        nv = not await is_clean_mode(chat_id)
        await set_clean_mode(chat_id, nv)
    elif key == "cleanplayer":
        nv = not await is_clean_player(chat_id)
        await set_clean_player(chat_id, nv)
    elif key == "autodj":
        nv = not await is_autodj(chat_id)
        await set_autodj(chat_id, nv)
    elif key == "welcomesong":
        nv = not await is_welcome_song(chat_id)
        await set_welcome_song(chat_id, nv)
    elif key == "autowelcome":
        nv = not await is_welcome_on(chat_id)
        await set_welcome_state(chat_id, "on" if nv else "off")
    elif key == "autoimposter":
        nv = not await check_pretender(chat_id)
        await (impo_on(chat_id) if nv else impo_off(chat_id))
    else:  # autolyrics
        nv = not await is_autolyrics(chat_id)
        await set_autolyrics(chat_id, nv)
        if nv:
            with contextlib.suppress(Exception):
                cur_q = db.get(chat_id)
                if cur_q and isinstance(cur_q[0], dict) and await is_active_chat(chat_id):
                    await start_auto_live_caption_if_enabled(chat_id, chat_id, cur_q[0])
        else:
            stop_live_caption(chat_id)
    return nv, f"{_badge(nv)} {key}: {'ᴏɴ' if nv else 'ᴏꜰꜰ'}"


async def _edit_or_send_panel(cb: CallbackQuery, text: str, markup: InlineKeyboardMarkup) -> None:
    """Safely update either a text panel or a photo/video help message without 1024-char truncation."""
    msg = cb.message
    if msg and (msg.photo or msg.video):
        if len(text) <= 1024:
            try:
                await msg.edit_caption(caption=text, parse_mode=ParseMode.HTML, reply_markup=markup)
                return
            except Exception:
                pass
        try:
            await app.send_message(msg.chat.id, text, parse_mode=ParseMode.HTML, reply_markup=markup)
            return
        except Exception:
            return
    with contextlib.suppress(Exception):
        await msg.edit_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)


@app.on_message(filters.command(["auto", "autopilot"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_owner_auto(_, message: Message):
    """Open Owner Zero-Touch Auto-Pilot Control Panel & Categorized Command Center."""
    uid = message.from_user.id if message.from_user else 0
    if uid not in SUDOERS:
        return await message.reply_text(
            "⛔ <b>ᴏɴʟʏ ʙᴏᴛ ᴏᴡɴᴇʀ / ꜱᴜᴅᴏᴇʀꜱ ᴄᴀɴ ᴄᴏɴᴛʀᴏʟ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ.</b>\n"
            "<i>ᴜꜱᴇ /allcmds ᴛᴏ ʙʀᴏᴡꜱᴇ ᴀʟʟ 470+ ᴏʀɢᴀɴɪᴢᴇᴅ ᴄᴏᴍᴍᴀɴᴅꜱ.</i>",
            parse_mode=ParseMode.HTML,
        )
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    chat_id = message.chat.id if message.chat else 0
    is_group = chat_id < 0

    if arg in ("cmds", "commands", "list", "hub"):
        return await message.reply_text(
            _render_hub_html(),
            parse_mode=ParseMode.HTML,
            reply_markup=_hub_markup("auto"),
        )

    if arg in ("all", "on", "enable", "1"):
        await set_all_global_auto(True)
        if is_group:
            await set_all_chat_auto(chat_id, True)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=True, trim=True)
    elif arg in ("off", "disable", "0"):
        if is_group:
            await set_all_chat_auto(chat_id, False)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=False, trim=False)
        else:
            await set_all_global_auto(False)

    page = 1 if arg in ("sys", "system", "engines") else 0
    status = await _collect_status(chat_id)
    await message.reply_text(
        _render_dashboard_html(status, message.chat.title if message.chat else "", page=page),
        parse_mode=ParseMode.HTML,
        reply_markup=_dashboard_markup(status, page=page),
    )


@app.on_message(filters.command(["allcmds", "commands"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def cmd_all_commands(_, message: Message):
    """Open the organized 10-category inline Command Directory with Back buttons."""
    await message.reply_text(
        _render_hub_html(),
        parse_mode=ParseMode.HTML,
        reply_markup=_hub_markup("cmd"),
    )


@app.on_callback_query(filters.regex(r"^auto_panel\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_owner_auto_panel(_, cb: CallbackQuery):
    parts = (cb.data or "").split("|")
    action = parts[1] if len(parts) > 1 else "home"
    uid = cb.from_user.id if cb.from_user else 0
    msg = cb.message
    chat_id = msg.chat.id if msg and msg.chat else 0
    chat_title = msg.chat.title if msg and msg.chat else ""
    is_group = chat_id < 0

    if action == "close":
        await cb.answer()
        with contextlib.suppress(Exception):
            await msg.delete()
        return

    if action == "to_start":
        await cb.answer()
        lang_code = await get_lang(chat_id or uid)
        _ = get_string(lang_code)
        is_priv = bool(msg and msg.chat and msg.chat.type == ChatType.PRIVATE)
        out = private_panel(_) if is_priv else start_panel(_)
        u_mention = cb.from_user.mention if cb.from_user else "ᴜꜱᴇʀ"
        await _edit_or_send_panel(
            cb,
            _["start_2"].format(u_mention, app.mention),
            InlineKeyboardMarkup(out),
        )
        return

    if action == "back_cmd":
        await cb.answer()
        if uid in SUDOERS:
            status = await _collect_status(chat_id)
            await _edit_or_send_panel(
                cb,
                _render_dashboard_html(status, chat_title, page=0),
                _dashboard_markup(status, page=0),
            )
        else:
            await _edit_or_send_panel(cb, _render_hub_html(), _hub_markup("cmd"))
        return

    if action == "hub":
        origin = parts[2] if len(parts) > 2 else "auto"
        await cb.answer()
        await _edit_or_send_panel(cb, _render_hub_html(), _hub_markup(origin))
        return

    if action == "cat":
        cat_key = parts[2] if len(parts) > 2 else _CAT_ORDER[0]
        try:
            page = int(parts[3]) if len(parts) > 3 else 0
        except ValueError:
            page = 0
        origin = parts[4] if len(parts) > 4 else "auto"
        text, markup = _render_category_page(cat_key, page, origin)
        await cb.answer()
        await _edit_or_send_panel(cb, text, markup)
        return

    if uid not in SUDOERS:
        return await cb.answer("⛔ ᴏᴡɴᴇʀ / ꜱᴜᴅᴏ ᴏɴʟʏ.", show_alert=True)

    if action == "export":
        await cb.answer("📄 ɢᴇɴᴇʀᴀᴛɪɴɢ .ᴛxᴛ ᴄᴏᴍᴍᴀɴᴅ ɢᴜɪᴅᴇ...")
        buf = io.BytesIO(_build_export_txt().encode("utf-8"))
        buf.name = "AnnieXMusic_Commands.txt"
        await app.send_document(
            chat_id,
            buf,
            caption=f"🤖 <b>ᴀʟʟ <code>{_total_command_triggers()}</code> ᴄᴏᴍᴍᴀɴᴅꜱ &amp; ᴇxᴘʟᴀɴᴀᴛɪᴏɴꜱ</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    dash_page = 0
    toast = "✅ ᴜᴘᴅᴀᴛᴇᴅ!"
    if action == "home":
        toast = ""
        try:
            dash_page = 1 if (len(parts) > 2 and int(parts[2]) == 1) else 0
        except ValueError:
            dash_page = 0
        await cb.answer()
    elif action == "allon":
        try:
            dash_page = 1 if (len(parts) > 2 and int(parts[2]) == 1) else 0
        except ValueError:
            dash_page = 0
        await set_all_global_auto(True)
        if is_group:
            await set_all_chat_auto(chat_id, True)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=True, trim=True)
            toast = "⚡ ᴀʟʟ 20 ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴇɴɢɪɴᴇꜱ ᴏɴ!"
        else:
            toast = "⚡ ᴀʟʟ 20 ɢʟᴏʙᴀʟ & ɢʀᴏᴜᴘ ᴇɴɢɪɴᴇꜱ ᴏɴ!"
    elif action == "alloff":
        try:
            dash_page = 1 if (len(parts) > 2 and int(parts[2]) == 1) else 0
        except ValueError:
            dash_page = 0
        if is_group:
            await set_all_chat_auto(chat_id, False)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=False, trim=False)
            toast = "⏸ ɢʀᴏᴜᴘ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴏꜰꜰ."
        else:
            await set_all_global_auto(False)
            toast = "⏸ ᴀʟʟ 20 ɢʟᴏʙᴀʟ ᴇɴɢɪɴᴇꜱ ᴏꜰꜰ."
    elif action == "allchats":
        try:
            dash_page = 1 if (len(parts) > 2 and int(parts[2]) == 1) else 0
        except ValueError:
            dash_page = 0
        await set_all_global_auto(True)
        cnt = await enable_all_existing_chats_auto()
        toast = f"🌐 ꜱʏɴᴄᴇᴅ {cnt} ɢʀᴏᴜᴘ ᴅᴏᴄꜱ + 20 ᴇɴɢɪɴᴇꜱ ᴏɴ!"
    elif action == "updnow":
        dash_page = 1
        await cb.answer("🔍 ᴄʜᴇᴄᴋɪɴɢ ᴜᴘꜱᴛʀᴇᴀᴍ...", show_alert=False)
        res = await check_and_run_auto_update_now()
        with contextlib.suppress(Exception):
            await cb.answer(str(res)[:180], show_alert=True)
        toast = ""
    elif action == "tog":
        key = parts[2] if len(parts) > 2 else ""
        try:
            dash_page = 1 if (len(parts) > 3 and int(parts[3]) == 1) else 0
        except ValueError:
            dash_page = 0
        _, toast = await _apply_global_or_chat_toggle(chat_id, key)

    if toast:
        with contextlib.suppress(Exception):
            await cb.answer(toast, show_alert=False)
    status = await _collect_status(chat_id)
    await _edit_or_send_panel(
        cb,
        _render_dashboard_html(status, chat_title, page=dash_page),
        _dashboard_markup(status, page=dash_page),
    )
