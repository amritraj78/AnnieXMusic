# Authored By Certified Coders © 2025
"""Owner Auto-Pilot Control Panel & Categorized Inline Command Center (/auto, /allcmds)."""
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
from AnnieXMedia.misc import SUDOERS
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
    is_active_chat,
    is_autodj,
    is_autoend,
    is_autolevel,
    is_autolyrics,
    is_autoplay,
    is_autotrim,
    is_autoupdate,
    is_clean_mode,
    is_clean_player,
    is_on_off,
    is_welcome_song,
    set_all_chat_auto,
    set_all_global_auto,
    set_autodj,
    set_autolevel,
    set_autolyrics,
    set_autotrim,
    set_clean_mode,
    set_clean_player,
    set_global_auto_pref,
    set_welcome_song,
)
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.misc import db
from config import BANNED_USERS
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
    gprefs = await get_global_auto_prefs() if not is_group else {}
    return {
        "is_group": is_group,
        "autoend": await is_autoend(),
        "autoupdate": await is_autoupdate(),
        "logger": await is_on_off(2),
        "autoplay": await (is_autoplay(chat_id) if is_group else _async_val(gprefs.get("autoplay", True))),
        "autolevel": await (is_autolevel(chat_id) if is_group else _async_val(gprefs.get("autolevel", True))),
        "autotrim": await (is_autotrim(chat_id) if is_group else _async_val(gprefs.get("autotrim", True))),
        "clean_mode": await (is_clean_mode(chat_id) if is_group else _async_val(gprefs.get("clean_mode", True))),
        "clean_player": await (is_clean_player(chat_id) if is_group else _async_val(gprefs.get("clean_player", True))),
        "autodj": await (is_autodj(chat_id) if is_group else _async_val(gprefs.get("autodj", True))),
        "autolyrics": await (is_autolyrics(chat_id) if is_group else _async_val(gprefs.get("autolyrics", True))),
        "welcome_song": await (is_welcome_song(chat_id) if is_group else _async_val(gprefs.get("welcome_song", True))),
        "heals": int(snap.get("heals", 0)),
    }


async def _async_val(val: Any) -> bool:
    return bool(val)


def _render_dashboard_html(status: dict[str, Any], chat_title: str) -> str:
    scope = (
        f"ɢʀᴏᴜᴘ ({html.escape(to_small_caps(chat_title or 'chat', keep_commands=False))})"
        if status["is_group"]
        else "ɢʟᴏʙᴀʟ / ᴘᴍ ꜱᴄᴏᴘᴇ"
    )
    total_cmds = _total_command_triggers()
    return (
        f"🎛️ <b>ᴀɴɴɪᴇ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ &amp; ᴄᴏᴍᴍᴀɴᴅ ᴄᴇɴᴛᴇʀ</b>\n"
        f"• <b>ꜱᴄᴏᴘᴇ :</b> <code>{scope}</code> · <b>ʜᴇᴀʟꜱ :</b> <code>{status['heals']}</code> · <b>ᴄᴍᴅꜱ :</b> <code>{total_cmds}</code>\n\n"
        "<b>🌐 ᴀᴜᴛᴏᴍᴀᴛɪᴏɴ ꜱᴛᴀᴛᴜꜱ</b>\n"
        f"• {_badge(status['autoend'])} <code>ᴀᴜᴛᴏᴇɴᴅ</code> · "
        f"{_badge(status['autoplay'])} <code>ᴀᴜᴛᴏᴘʟᴀʏ</code> · "
        f"{_badge(status['autodj'])} <code>ᴀᴜᴛᴏᴅᴊ</code>\n"
        f"• {_badge(status['autolyrics'])} <code>ᴀᴜᴛᴏʟʀᴄ</code> · "
        f"{_badge(status['autolevel'])} <code>ᴀᴜᴛᴏʟᴇᴠᴇʟ</code> · "
        f"{_badge(status['autotrim'])} <code>ᴀᴜᴛᴏᴛʀɪᴍ</code>\n"
        f"• {_badge(status['clean_mode'])} <code>ᴄʟᴇᴀɴꜰɪʟᴛᴇʀ</code> · "
        f"{_badge(status['clean_player'])} <code>1-ᴄᴀʀᴅ</code> · "
        f"{_badge(status['welcome_song'])} <code>ɢʀᴇᴇᴛᴠᴄ</code>\n"
        f"• {_badge(status['autoupdate'])} <code>ᴀᴜᴛᴏᴜᴘᴅ</code> · "
        f"{_badge(status['logger'])} <code>ʟᴏɢɢᴇʀ</code>\n\n"
        "💡 <i>ᴛᴀᴘ ᴀɴʏ ꜱᴡɪᴛᴄʜ ᴛᴏ ᴛᴏɢɢʟᴇ ʟɪᴠᴇ, ᴏʀ ᴏᴘᴇɴ ᴀɴʏ ᴄᴀᴛᴇɢᴏʀʏ ʙᴜᴛᴛᴏɴ ʙᴇʟᴏᴡ ꜰᴏʀ ᴏʀɢᴀɴɪᴢᴇᴅ ᴄᴏᴍᴍᴀɴᴅꜱ &amp; ɢᴜɪᴅᴇꜱ.</i>"
    )


def _dashboard_markup(status: dict[str, Any]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("⚡ ᴀʟʟ ᴀᴜᴛᴏ ᴏɴ", callback_data="auto_panel|allon|0"),
            InlineKeyboardButton("⏸ ᴀʟʟ ᴀᴜᴛᴏ ᴏꜰꜰ", callback_data="auto_panel|alloff|0"),
        ],
        [
            InlineKeyboardButton("🌐 ꜱʏɴᴄ ᴀʟʟ ɢʀᴏᴜᴘꜱ", callback_data="auto_panel|allchats|0"),
            InlineKeyboardButton(f"📚 ᴀʟʟ ᴄᴍᴅꜱ ({_total_command_triggers()})", callback_data="auto_panel|hub|0"),
        ],
        [
            InlineKeyboardButton(f"{_badge(status['autoend'])} ᴀᴜᴛᴏᴇɴᴅ", callback_data="auto_panel|tog|autoend"),
            InlineKeyboardButton(f"{_badge(status['autoplay'])} ᴀᴜᴛᴏᴘʟᴀʏ", callback_data="auto_panel|tog|autoplay"),
            InlineKeyboardButton(f"{_badge(status['autodj'])} ᴀᴜᴛᴏᴅᴊ", callback_data="auto_panel|tog|autodj"),
        ],
        [
            InlineKeyboardButton(f"{_badge(status['autolyrics'])} ᴀᴜᴛᴏʟʀᴄ", callback_data="auto_panel|tog|autolyrics"),
            InlineKeyboardButton(f"{_badge(status['autolevel'])} ʟᴇᴠᴇʟᴇʀ", callback_data="auto_panel|tog|autolevel"),
            InlineKeyboardButton(f"{_badge(status['autotrim'])} ꜱɪʟᴇɴᴄᴇ", callback_data="auto_panel|tog|autotrim"),
        ],
        [
            InlineKeyboardButton(f"{_badge(status['clean_mode'])} ꜰɪʟᴛᴇʀ", callback_data="auto_panel|tog|cleanmode"),
            InlineKeyboardButton(f"{_badge(status['clean_player'])} 1-ᴄᴀʀᴅ", callback_data="auto_panel|tog|cleanplayer"),
            InlineKeyboardButton(f"{_badge(status['welcome_song'])} ɢʀᴇᴇᴛᴠᴄ", callback_data="auto_panel|tog|welcomesong"),
        ],
        [
            InlineKeyboardButton(f"{_badge(status['autoupdate'])} ᴀᴜᴛᴏ-ᴜᴘᴅ", callback_data="auto_panel|tog|autoupdate"),
            InlineKeyboardButton(f"{_badge(status['logger'])} ʟᴏɢɢᴇʀ", callback_data="auto_panel|tog|logger"),
            InlineKeyboardButton("🔄 ᴜᴘᴅ ɴᴏᴡ", callback_data="auto_panel|updnow|0"),
        ],
    ]
    for i in range(0, len(_CAT_ORDER), 2):
        row = []
        for key in _CAT_ORDER[i : i + 2]:
            label = COMMAND_CATEGORIES[key][0]
            row.append(InlineKeyboardButton(label, callback_data=f"auto_panel|cat|{key}|0"))
        rows.append(row)
    rows.append(
        [
            InlineKeyboardButton("📄 ᴇxᴘᴏʀᴛ .ᴛxᴛ", callback_data="auto_panel|export|0"),
            InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def _render_hub_html() -> str:
    total = _total_command_triggers()
    lines = [
        f"📚 <b>ᴀɴɴɪᴇ ɪɴʟɪɴᴇ ᴄᴏᴍᴍᴀɴᴅ ᴄᴇɴᴛᴇʀ</b> (<code>{total} ᴛʀɪɢɢᴇʀꜱ</code>)\n",
        "<i>ᴛᴀᴘ ᴀɴʏ ᴄᴀᴛᴇɢᴏʀʏ ʙᴜᴛᴛᴏɴ ʙᴇʟᴏᴡ ᴛᴏ ᴠɪᴇᴡ ᴏʀɢᴀɴɪᴢᴇᴅ ᴄᴏᴍᴍᴀɴᴅꜱ ᴡɪᴛʜ ᴀʟɪᴀꜱᴇꜱ &amp; ꜰᴜʟʟ ᴇxᴘʟᴀɴᴀᴛɪᴏɴꜱ :</i>\n",
    ]
    for key in _CAT_ORDER:
        title, items = COMMAND_CATEGORIES[key]
        lines.append(f"• <b>{title}</b> — <code>{len(items)}</code> ɢʀᴏᴜᴘꜱ")
    return "\n".join(lines)


def _hub_markup() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(_CAT_ORDER), 2):
        row = []
        for key in _CAT_ORDER[i : i + 2]:
            row.append(
                InlineKeyboardButton(
                    COMMAND_CATEGORIES[key][0],
                    callback_data=f"auto_panel|cat|{key}|0",
                )
            )
        rows.append(row)
    rows.append(
        [
            InlineKeyboardButton("🎛️ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ", callback_data="auto_panel|home|0"),
            InlineKeyboardButton("📄 ᴇxᴘᴏʀᴛ .ᴛxᴛ", callback_data="auto_panel|export|0"),
            InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def _render_category_page(cat_key: str, page: int) -> tuple[str, InlineKeyboardMarkup]:
    key = cat_key if cat_key in COMMAND_CATEGORIES else _CAT_ORDER[0]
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
    lines.append("\n<i>ᴛᴀᴘ ◀️ / ▶️ ᴛᴏ ʙʀᴏᴡꜱᴇ ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅꜱ ɪɴ ᴛʜɪꜱ ꜱᴇᴄᴛɪᴏɴ.</i>")

    rows: list[list[InlineKeyboardButton]] = []
    if total_pages > 1:
        prev_p = (page_idx - 1) % total_pages
        next_p = (page_idx + 1) % total_pages
        rows.append(
            [
                InlineKeyboardButton("◀️ ᴘʀᴇᴠ", callback_data=f"auto_panel|cat|{key}|{prev_p}"),
                InlineKeyboardButton(f"📄 {page_idx + 1}/{total_pages}", callback_data=f"auto_panel|cat|{key}|{page_idx}"),
                InlineKeyboardButton("ɴᴇxᴛ ▶️", callback_data=f"auto_panel|cat|{key}|{next_p}"),
            ]
        )

    cat_pos = _CAT_ORDER.index(key)
    prev_cat = _CAT_ORDER[(cat_pos - 1) % len(_CAT_ORDER)]
    next_cat = _CAT_ORDER[(cat_pos + 1) % len(_CAT_ORDER)]
    rows.append(
        [
            InlineKeyboardButton(f"⬅ {COMMAND_CATEGORIES[prev_cat][0]}", callback_data=f"auto_panel|cat|{prev_cat}|0"),
            InlineKeyboardButton(f"{COMMAND_CATEGORIES[next_cat][0]} ➡", callback_data=f"auto_panel|cat|{next_cat}|0"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton("📚 ᴄᴀᴛᴇɢᴏʀɪᴇꜱ", callback_data="auto_panel|hub|0"),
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
    if key == "autoend":
        if await is_autoend():
            await autoend_off()
            return False, "⛔ ᴀᴜᴛᴏᴇɴᴅ ᴅɪꜱᴀʙʟᴇᴅ"
        await autoend_on()
        return True, "✅ ᴀᴜᴛᴏᴇɴᴅ ᴇɴᴀʙʟᴇᴅ"
    if key == "autoupdate":
        if await is_autoupdate():
            await autoupdate_off()
            return False, "⛔ ᴀᴜᴛᴏ-ᴜᴘᴅᴀᴛᴇ ᴅɪꜱᴀʙʟᴇᴅ"
        await autoupdate_on()
        return True, "✅ ᴀᴜᴛᴏ-ᴜᴘᴅᴀᴛᴇ ᴇɴᴀʙʟᴇᴅ"
    if key == "logger":
        if await is_on_off(2):
            await add_off(2)
            return False, "⛔ ʟᴏɢɢᴇʀ ᴅɪꜱᴀʙʟᴇᴅ"
        await add_on(2)
        return True, "✅ ʟᴏɢɢᴇʀ ᴇɴᴀʙʟᴇᴅ"

    db_field_map = {
        "autoplay": "autoplay",
        "autolevel": "autolevel",
        "autotrim": "autotrim",
        "cleanmode": "clean_mode",
        "cleanplayer": "clean_player",
        "autodj": "autodj",
        "welcomesong": "welcome_song",
        "autolyrics": "autolyrics",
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
    """Open Owner Auto-Pilot Control Panel & Categorized Inline Command Center."""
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

    if arg in ("all", "cmds", "commands", "list"):
        return await message.reply_text(
            _render_hub_html(),
            parse_mode=ParseMode.HTML,
            reply_markup=_hub_markup(),
        )

    if arg in ("on", "enable", "1"):
        await autoend_on()
        if is_group:
            await set_all_chat_auto(chat_id, True)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=True, trim=True)
        else:
            await set_all_global_auto(True)
    elif arg in ("off", "disable", "0"):
        if is_group:
            await set_all_chat_auto(chat_id, False)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=False, trim=False)
        else:
            await set_all_global_auto(False)

    status = await _collect_status(chat_id)
    await message.reply_text(
        _render_dashboard_html(status, message.chat.title if message.chat else ""),
        parse_mode=ParseMode.HTML,
        reply_markup=_dashboard_markup(status),
    )


@app.on_message(filters.command(["allcmds", "commands"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def cmd_all_commands(_, message: Message):
    """Open the organized 10-category inline Command Directory."""
    await message.reply_text(
        _render_hub_html(),
        parse_mode=ParseMode.HTML,
        reply_markup=_hub_markup(),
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

    if action == "hub":
        await cb.answer()
        await _edit_or_send_panel(cb, _render_hub_html(), _hub_markup())
        return

    if action == "cat":
        cat_key = parts[2] if len(parts) > 2 else _CAT_ORDER[0]
        try:
            page = int(parts[3]) if len(parts) > 3 else 0
        except ValueError:
            page = 0
        text, markup = _render_category_page(cat_key, page)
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

    toast = "✅ ᴜᴘᴅᴀᴛᴇᴅ!"
    if action == "home":
        toast = ""
        await cb.answer()
    elif action == "allon":
        await autoend_on()
        if is_group:
            await set_all_chat_auto(chat_id, True)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=True, trim=True)
            toast = "⚡ ɢʀᴏᴜᴘ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴏɴ!"
        else:
            await set_all_global_auto(True)
            toast = "⚡ ɢʟᴏʙᴀʟ & ɢʀᴏᴜᴘ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴏɴ!"
    elif action == "alloff":
        if is_group:
            await set_all_chat_auto(chat_id, False)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=False, trim=False)
            toast = "⏸ ɢʀᴏᴜᴘ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴏꜰꜰ."
        else:
            await set_all_global_auto(False)
            toast = "⏸ ɢʟᴏʙᴀʟ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴏꜰꜰ."
    elif action == "allchats":
        await autoend_on()
        await set_all_global_auto(True)
        cnt = await enable_all_existing_chats_auto()
        toast = f"🌐 ꜱʏɴᴄᴇᴅ {cnt} ɢʀᴏᴜᴘ ᴅᴏᴄꜱ + ɢʟᴏʙᴀʟ ᴅᴇꜰᴀᴜʟᴛꜱ ᴏɴ!"
    elif action == "updnow":
        await cb.answer("🔍 ᴄʜᴇᴄᴋɪɴɢ ᴜᴘꜱᴛʀᴇᴀᴍ...", show_alert=False)
        res = await check_and_run_auto_update_now()
        with contextlib.suppress(Exception):
            await cb.answer(str(res)[:180], show_alert=True)
        toast = ""
    elif action == "tog":
        key = parts[2] if len(parts) > 2 else ""
        _, toast = await _apply_global_or_chat_toggle(chat_id, key)

    if toast:
        with contextlib.suppress(Exception):
            await cb.answer(toast, show_alert=False)
    status = await _collect_status(chat_id)
    await _edit_or_send_panel(
        cb,
        _render_dashboard_html(status, chat_title),
        _dashboard_markup(status),
    )
