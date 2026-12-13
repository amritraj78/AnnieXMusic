# Authored By Certified Coders © 2025
"""Owner Zero-Touch Auto-Pilot Panel (20 Engines) & Clean 3-Column Inline Command Center."""
from __future__ import annotations

import asyncio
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
from AnnieXMedia.utils.inline.start import private_panel, start_panel
from config import BANNED_USERS, SUPPORT_CHAT
from strings import get_string
from strings.helpers import to_small_caps


# Clean 15-category 3-column grid (matching /help aesthetic; <= 8 chars per button, zero clipping).
COMMAND_CATEGORIES: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "play": (
        "ᴘʟᴀʏ",
        [
            ("/play | /vplay <ꜱᴏɴɢ|ᴜʀʟ>", "Stream audio or video in VC"),
            ("/playforce | /vplayforce", "Skip queue and play track right now"),
            ("/dedicate | /vdedicate", "Dedicate a love or special song card"),
            ("/confess | /secretplay | /crushsong", "Send anonymous secret confession song"),
            ("/findsong | /identify | /voiceplay", "Identify song by voice, audio or lyrics"),
            ("/playmode | /mode", "Configure search, admin and direct play"),
            ("/roulette | /mysteryplay", "Spin blind mystery roulette track in VC"),
            ("/lyrics | /lyric", "Fetch song lyrics by name or playing track"),
            ("/song | /dl", "Download MP3 audio or MP4 video file"),
            ("/artist | /singer", "Search top tracks & info by artist"),
        ],
    ),
    "radio": (
        "ʀᴀᴅɪᴏ",
        [
            ("/radio | /vibes [ᴍᴏᴏᴅ]", "Start 24/7 AI genre radio in VC"),
            ("/autoplay | /smartradio [ᴏɴ|ᴏꜰꜰ]", "Auto-queue similar hits after queue ends"),
            ("/save | /bookmark", "Save playing track to personal favorites"),
            ("/favs | /saved", "View and stream your bookmarked tracks"),
            ("/importplaylist | /saveplaylist <ᴜʀʟ>", "Import Spotify, YouTube or Apple playlist"),
            ("/playplaylist | /mylist", "Stream up to 10 tracks from saved playlists"),
            ("/gadd | /groupadd", "Add song to collaborative group playlist"),
            ("/gplaylist | /groupplaylist | /gplay", "View or play group playlist"),
            ("/gremove | /groupremove", "Remove track from group playlist"),
        ],
    ),
    "dna": (
        "ᴅɴᴀ",
        [
            ("/similar | /morelikethis [1-5]", "Auto-queue 1-5 tracks like current song"),
            ("/toptracks | /charts | /topsongs", "View top-played group & global charts"),
            ("/vibe | /like", "Like current song to boost vibe & charts"),
            ("/wrapped | /mywrapped", "Generate personal Listening Wrapped card"),
            ("/musicdna | /aura | /myaura", "Reveal your Music DNA taste aura card"),
            ("/npcard | /storycard", "Render shareable Now-Playing story card"),
        ],
    ),
    "vcfx": (
        "ᴠᴄ-ꜰx",
        [
            ("/pause | /resume | /skip | /next", "Pause, resume or skip active VC song"),
            ("/voteskip | /stop | /end", "Start listener skip poll or stop VC stream"),
            ("/seek | /seekback <ꜱᴇᴄ>", "Jump forward or rewind inside track"),
            ("/volume | /vol <10-200>", "Adjust Voice Chat stream volume"),
            ("/speed | /slow | /playback", "Adjust playback speed (0.5x to 2.0x)"),
            ("/bass | /8d | /lofi | /vocal | /vocaloff", "Bass Boost, 8D Spatial, Lo-Fi & Vocals"),
            ("/karaoke | /concert | /chipmunk | /vaporwave", "Karaoke, Concert, Chipmunk & Vaporwave"),
            ("/slowed | /nightcore | /normal | /resetfx", "Slowed+Reverb, Nightcore or reset FX"),
            ("/vquality [ᴀᴜᴛᴏ|480ᴘ|720ᴘ] | /247", "Switch video quality or 24/7 ambient mode"),
            ("/sleeptimer | /stimer | /autostop [ᴍɪɴ]", "Schedule auto-stop sleep timer"),
            ("/livecaption | /lrc", "Synced scrolling lyrics ticker in chat"),
            ("/clip | /ringtone [ᴍᴍ:ꜱꜱ] [ꜱ]", "Cut and send MP3 ringtone clip"),
        ],
    ),
    "cplay": (
        "ᴄ-ᴘʟᴀʏ",
        [
            ("/channelplay [ᴄʜᴀɴɴᴇʟ|ᴅɪꜱᴀʙʟᴇ]", "Link/unlink a broadcast channel for VC"),
            ("/cplay | /cvplay | /cplayforce | /cvplayforce", "Stream audio/video to linked channel"),
            ("/cplaynext | /cvplaynext", "Insert track #1 up-next in channel VC"),
            ("/cdedicate | /croulette | /csave | /csimilar", "Channel dedicate, roulette, save, similar"),
            ("/cpause | /cresume | /cskip | /cnext | /cstop | /cend", "Channel playback transport controls"),
            ("/cvoteskip | /cqueue | /cplayer | /cplaying", "Channel skip vote, queue & player"),
            ("/cremove | /cmove | /cjump | /cshuffle | /cloop", "Edit, reorder, shuffle or loop channel queue"),
            ("/cseek | /cseekback | /cvolume | /cvol", "Seek & adjust volume in channel VC"),
            ("/cspeed | /cslow | /cplayback | /c247", "Speed presets & 24/7 channel mode"),
            ("/cbass | /c8d | /clofi | /cvocal | /ckaraoke", "Channel Bass, 8D, Lo-Fi, Vocal & Karaoke"),
            ("/cconcert | /cchipmunk | /cvaporwave | /cslowed | /cnightcore | /cnormal", "Channel Concert, Nightcore & reset FX"),
            ("/cvquality | /csleeptimer | /cstimer | /cautostop | /cclip | /clivecaption", "Channel quality, sleep timer, clip & lyrics"),
            ("/cautolevel | /cautotrim | /cautolyrics | /cfairqueue | /crequestmode", "Channel loudness, trim, lyrics & DJ rules"),
        ],
    ),
    "shuffle": (
        "ꜱʜᴜꜰꜰʟᴇ",
        [
            ("/queue | /player | /playing", "View upcoming queue & interactive player"),
            ("/playnext | /vplaynext <ꜱᴏɴɢ>", "Insert requested song at #1 up next"),
            ("/remove | /qdel <#|last>", "Remove a queued track by index"),
            ("/move <ꜰʀᴏᴍ> <ᴛᴏ> | /jump <#>", "Reorder queue or jump straight to track"),
            ("/shuffle | /loop [1-10|ᴏɴ|ᴏꜰꜰ]", "Randomize queue or loop current song"),
            ("/fairqueue [1-10|0]", "Limit queued songs per user"),
            ("/requestmode | /djmode [ᴏɴ|ᴏꜰꜰ]", "Require admin approval for requests"),
            ("/autolevel | /normalize", "Auto-balance quiet & loud songs in VC"),
            ("/autotrim | /silencetrim", "Auto-trim dead intro silence in VC"),
            ("/autodj | /djvoice", "AI DJ voice transitions every 3 tracks"),
            ("/autolyrics | /cleanmode | /cleanfilter", "Auto synced lyrics & spam/2h+ filter"),
            ("/cleanplayer | /singlecard | /welcomesong | /welcomevc", "Single card cleanup & VC greet"),
            ("/blockword | /blockartist | /unblockword", "Block specific song words or artists"),
        ],
    ),
    "social": (
        "ꜱᴏᴄɪᴀʟ",
        [
            ("/quiz | /musicquiz [ᴘᴀᴄᴋ|ʀᴏᴜɴᴅꜱ|ꜱᴛᴏᴘ]", "Play multi-round music guess quiz (+XP)"),
            ("/lyricquiz | /finishlyric", "Finish-the-lyric trivia round in group"),
            ("/songbattle | /battle <ᴀ> vs <ʙ>", "25s vote battle for next VC track (+XP)"),
            ("/twin | /compatibility | /musictwin", "Check taste match % with replied user"),
            ("/djboard | /halloffame", "Group top DJs & quiz XP leaderboard"),
            ("/quests | /dailyquests", "Daily music & arcade missions for XP"),
            ("/ambient | /focusmusic [ᴍᴏᴏᴅ]", "Stream rain or lo-fi focus soundscape"),
            ("/pomodoro | /study [ᴍɪɴ]", "Pomodoro study timer synced to audio"),
            ("/partytime | /parties | /cancelparty", "Sync playback across multi-group rooms"),
            ("/partylink | /unpartylink", "Link or unlink Watch Party room"),
        ],
    ),
    "games": (
        "ɢᴀᴍᴇꜱ",
        [
            ("/app | /webapp | /miniapp", "Open Velvet Aurora Music Mini App"),
            ("/game | /arcade", "Open 13-in-1 Neon Arcade Mini App"),
            ("/challenge | /arcadebattle [ɢᴀᴍᴇ]", "Post group arcade battle challenge card"),
            ("/chess | /ludo | /ttt | /tictactoe", "Launch Chess, Ludo or Tic-Tac-Toe"),
            ("/shooter | /tetris | /stack | /wordle", "Launch Shooter, Tetris, Stack or Wordle"),
            ("/rps [ʀᴇᴘʟʏ]", "Play Rock-Paper-Scissors vs Bot or friend"),
            ("/wordchain | /antakshari | /stopwordchain", "Live timer group Antakshari / Word Chain"),
            ("/dice | /dart | /basket | /ball | /football | /jackpot", "Roll animated Telegram dice & sports"),
            ("/truth | /dare | /bored", "Truth/Dare party cards & activity ideas"),
            ("/couple | /love | /wish | /cute", "Daily couple match, love & wish checks"),
        ],
    ),
    "masti": (
        "ᴍᴀꜱᴛɪ",
        [
            ("/cutie | /hot | /sexy | /horny", "Fun percentage meter card with GIF"),
            ("/gay | /lesbian | /boob | /cock", "Playful percentage meter cards"),
            ("/waifu | /meme", "Random anime waifu pic or viral meme"),
            ("/hug | /kiss | /slap | /pat | /punch", "Send anime reaction GIF (reply target)"),
            ("/bite | /cuddle | /wink | /poke | /tickle", "Playful anime affection & poke GIFs"),
            ("/dance | /blush | /smug | /yeet | /happy", "Anime emotion reaction GIFs"),
            ("/baka | /stare | /wave | /shrug | /sleep | /lurk", "Classic anime expression GIFs"),
            ("/highfive | /shoot | /nod | /nope | /feed", "Interactive action anime GIFs"),
            ("/nom | /yawn | /facepalm | /think | /peck | /smile", "Neko gesture & expression GIFs"),
        ],
    ),
    "admin": (
        "ᴀᴅᴍɪɴ",
        [
            ("/auth | /unauth | /authlist | /authusers", "Allow non-admins to control VC playback"),
            ("/settings | /setting", "Open interactive group bot settings"),
            ("/admincache | /reload | /refresh | /reboot", "Refresh group admin permissions cache"),
            ("/promote | /fullpromote | /demote | /tempadmin", "Grant/revoke limited, full or temp admin"),
            ("/ban | /unban | /tban | /dban | /sban", "Ban, unban, timed, delete+ban or silent"),
            ("/kick | /kickme | /mute | /unmute | /tmute", "Kick, self-kick, mute or timed-mute"),
            ("/pin | /unpin | /settitle | /setdescription | /setdiscription", "Manage pinned posts, title & bio"),
            ("/setphoto | /removephoto | /welcome | /zombies | /imposter", "Group PFP, banners, zombies & watcher"),
            ("/admins | /staff | /bots | /givelink", "View staff/bots roster & invite link"),
            ("/lang | /setlang | /language", "Change bot reply language in group"),
            ("/userbotjoin | /assistantjoin | /userbotleave", "Add or remove music assistant in chat"),
            ("/vcinfo | /vcmembers | /user | /groupdata", "Inspect VC listeners & export members"),
        ],
    ),
    "massact": (
        "ᴍᴀꜱꜱ-ᴀᴄᴛ",
        [
            ("/purge | /spurge | /del", "Delete single, range or silent range"),
            ("/deleteall", "Clear full group chat history (confirm)"),
            ("/kickall", "Kick all non-admin members (owner)"),
            ("/banall | /unbanall", "Ban or unban all members (owner)"),
            ("/muteall | /unmuteall | /unpinall", "Mute, unmute or unpin all (owner)"),
        ],
    ),
    "tagall": (
        "ᴛᴀɢ-ᴀʟʟ",
        [
            ("/utag | /all | /mention <ᴛᴇxᴛ>", "Mention all group members in batches"),
            ("/cancel | /ustop", "Stop running /utag mention loop"),
            ("/tagall | /gmtag | /gntag | /hitag", "Themed morning, night & hi tagger"),
            ("/lifetag | /shayari", "Quotes & shayari batch tagger loops"),
            ("/tagstop | /tagoff | /gmstop | /gnstop | /histop | /lifestop | /shayarioff", "Stop any running fun tag loop"),
        ],
    ),
    "tools": (
        "ᴛᴏᴏʟꜱ",
        [
            ("/start | /help | /commands | /ping", "Start panel, help menu & ping latency"),
            ("/stats | /gstats | /dbstats | /repo | /bug", "Global stats, MongoDB stats & bug report"),
            ("/tts | /voices | /voiceall | /extract", "AI text-to-speech & extract MP3"),
            ("/getdraw | /upscale | /rmbg", "AI image art, upscale & remove background"),
            ("/write | /day | /qr | /q", "Handwriting sheet, weekday, QR & Quotly"),
            ("/kang | /packkang | /mmf | /tiny | /stickerid | /stid | /stdl", "Create/clone packs, meme text & stickers"),
            ("/font | /fonts | /encode | /decode | /genpw | /genpassword", "Stylish fonts, hex code & strong pass"),
            ("/tr | /short | /unshort | /tgm | /tgt | /telegraph | /webdl | /phone", "Translate, URLs, Telegraph & web tools"),
        ],
    ),
    "lookup": (
        "ʟᴏᴏᴋᴜᴘ",
        [
            ("/id | /info | /userinfo | /whois | /sg", "Telegram IDs, user profile & name history"),
            ("/github | /git | /allrepo | /pypi", "GitHub profile, repos & PyPI package info"),
            ("/anime | /movie | /weather", "Anime/Movie details & live forecast"),
            ("/ip | /domain | /mongochk", "Geo-IP, WHOIS/DNS & MongoDB URI checker"),
        ],
    ),
    "owner": (
        "ᴏᴡɴᴇʀ",
        [
            ("/auto | /autopilot | /allcmds", "20-engine Auto-Pilot & Command Center"),
            ("/autoend | /autoupdate", "Auto-leave empty VC & git auto-updater"),
            ("/selfheal | /heal | /cachestats | /storage | /cleanstorage", "Self-heal watchdog & storage cleanup"),
            ("/logger | /maintenance | /setmenubutton", "Play logger, maintenance & Mini App button"),
            ("/activevc | /activevoice | /vc | /activev | /activevideo | /avc | /ac | /av", "List & count active audio/video VCs"),
            ("/link | /invitelink <ᴄʜᴀᴛ_ɪᴅ>", "Fetch invite link for any served group"),
            ("/addsudo | /delsudo | /rmsudo | /sudolist | /listsudo | /sudoers | /delallsudo", "Add, remove, list or clear Sudoers"),
            ("/gban | /globalban | /ungban | /gbannedusers | /gbanlist", "Globally ban/unban users across chats"),
            ("/block | /unblock | /blocked | /blockedusers | /blusers", "Globally ignore or unblock users"),
            ("/blchat | /blacklistchat | /whitelistchat | /unblacklistchat | /unblchat | /blchats | /blacklistedchats", "Blacklist/whitelist served groups"),
            ("/broadcast | /post | /botschk | /leavegroup | .leaveall", "Broadcast, post, bot check & leave idle"),
            ("/backup | /restore | /setcookies | /cookiestatus | /clearcookies", "MongoDB ZIP backup/restore & cookies"),
            ("/getlog | /logs | /getlogs | /update | /gitpull | /restart", "Runtime logs, git pull & restart bot"),
            ("/speedtest | /spt | /eval | /sh", "Server speedtest, Python eval & shell"),
        ],
    ),
}

_CAT_ORDER = (
    "play", "radio", "dna",
    "vcfx", "cplay", "shuffle",
    "social", "games", "masti",
    "admin", "massact", "tagall",
    "tools", "lookup", "owner",
)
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

    async def _v(val: bool) -> bool:
        return bool(val)

    (
        ap,
        al,
        at,
        cm,
        cp,
        adj,
        alyr,
        ws,
        aw,
        ai,
        ae,
        alev,
        apf,
        ac,
        ah,
        ast,
        ab,
        au,
        aa,
        lg,
    ) = await asyncio.gather(
        is_autoplay(chat_id) if is_group else _v(gprefs.get("autoplay", True)),
        is_autolevel(chat_id) if is_group else _v(gprefs.get("autolevel", True)),
        is_autotrim(chat_id) if is_group else _v(gprefs.get("autotrim", True)),
        is_clean_mode(chat_id) if is_group else _v(gprefs.get("clean_mode", True)),
        is_clean_player(chat_id) if is_group else _v(gprefs.get("clean_player", True)),
        is_autodj(chat_id) if is_group else _v(gprefs.get("autodj", True)),
        is_autolyrics(chat_id) if is_group else _v(gprefs.get("autolyrics", True)),
        is_welcome_song(chat_id) if is_group else _v(gprefs.get("welcome_song", True)),
        is_welcome_on(chat_id) if is_group else _v(gprefs.get("autowelcome", True)),
        check_pretender(chat_id) if is_group else _v(gprefs.get("autoimposter", True)),
        is_autoend(),
        is_autoleave(),
        is_autoprefetch(),
        is_autocache(),
        is_autoheal(),
        is_autostorage(),
        is_autobackup(),
        is_autoupdate(),
        is_autoadmin_sync(),
        is_on_off(2),
    )
    return {
        "is_group": is_group,
        "autoplay": ap,
        "autolevel": al,
        "autotrim": at,
        "clean_mode": cm,
        "clean_player": cp,
        "autodj": adj,
        "autolyrics": alyr,
        "welcome_song": ws,
        "autowelcome": aw,
        "autoimposter": ai,
        "autoend": ae,
        "autoleave": alev,
        "autoprefetch": apf,
        "autocache": ac,
        "autoheal": ah,
        "autostorage": ast,
        "autobackup": ab,
        "autoupdate": au,
        "autoadmin": aa,
        "logger": lg,
        "heals": int(snap.get("recoveries", 0)),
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
        f"🎛️ <b>ᴀɴɴɪᴇ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ</b>  [<code>{page + 1}/2</code>]\n"
        f"• <b>ꜱᴄᴏᴘᴇ :</b> <code>{scope}</code> · <b>ᴀᴄᴛɪᴠᴇ :</b> <code>{active_cnt}/20</code> · <b>ᴄᴍᴅꜱ :</b> <code>{total_cmds}</code>\n\n"
    )
    if page == 0:
        body = (
            "<b>🎵 ᴍᴜꜱɪᴄ &amp; ɢʀᴏᴜᴘ ᴀᴜᴛᴏ (1/2)</b>\n"
            f"• {_badge(status['autoplay'])} <code>ᴀᴜᴛᴏᴘʟᴀʏ</code> · "
            f"{_badge(status['autodj'])} <code>ᴀᴜᴛᴏᴅᴊ</code> · "
            f"{_badge(status['autolyrics'])} <code>ᴀᴜᴛᴏʟʀᴄ</code>\n"
            f"• {_badge(status['autolevel'])} <code>ʟᴇᴠᴇʟᴇʀ</code> · "
            f"{_badge(status['autotrim'])} <code>ᴛʀɪᴍ</code> · "
            f"{_badge(status['clean_mode'])} <code>ꜰɪʟᴛᴇʀ</code>\n"
            f"• {_badge(status['clean_player'])} <code>1-ᴄᴀʀᴅ</code> · "
            f"{_badge(status['welcome_song'])} <code>ɢʀᴇᴇᴛᴠᴄ</code> · "
            f"{_badge(status['autowelcome'])} <code>ᴡᴇʟᴄᴏᴍᴇ</code> · "
            f"{_badge(status['autoimposter'])} <code>ɪᴍᴘᴏꜱᴛᴇʀ</code>\n\n"
            "ᴛᴀᴘ ⚡ ᴀʟʟ ᴀᴜᴛᴏ ᴏɴ ꜰᴏʀ ᴢᴇʀᴏ-ᴛᴏᴜᴄʜ ᴍᴏᴅᴇ, ᴏʀ ᴏᴘᴇɴ 📚 ᴀʟʟ ᴄᴍᴅꜱ."
        )
    else:
        body = (
            "<b>🚀 ꜱʏꜱᴛᴇᴍ ᴇɴɢɪɴᴇꜱ (2/2)</b>\n"
            f"• {_badge(status['autoend'])} <code>ᴀᴜᴛᴏᴇɴᴅ</code> · "
            f"{_badge(status['autoleave'])} <code>ᴀᴜᴛᴏʟᴇᴀᴠᴇ</code> · "
            f"{_badge(status['autoprefetch'])} <code>ᴘʀᴇꜰᴇᴛᴄʜ</code>\n"
            f"• {_badge(status['autocache'])} <code>ᴛɢ-ᴄᴀᴄʜᴇ</code> · "
            f"{_badge(status['autoheal'])} <code>ꜱᴇʟꜰ-ʜᴇᴀʟ</code> ({status['heals']}) · "
            f"{_badge(status['autostorage'])} <code>ᴄʟᴇᴀɴ</code>\n"
            f"• {_badge(status['autobackup'])} <code>ʙᴀᴄᴋᴜᴘ</code> · "
            f"{_badge(status['autoupdate'])} <code>ᴀᴜᴛᴏ-ᴜᴘᴅ</code> · "
            f"{_badge(status['autoadmin'])} <code>ᴀᴅᴍɪɴ</code> · "
            f"{_badge(status['logger'])} <code>ʟᴏɢɢᴇʀ</code>"
        )
    return header + body


def _dashboard_markup(status: dict[str, Any], page: int = 0) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton("⚡ ᴀʟʟ ᴀᴜᴛᴏ ᴏɴ", callback_data=f"auto_panel|allon|{page}"),
            InlineKeyboardButton("⏸ ᴀʟʟ ᴀᴜᴛᴏ ᴏꜰꜰ", callback_data=f"auto_panel|alloff|{page}"),
        ],
        [
            InlineKeyboardButton("🌐 ꜱʏɴᴄ ɢʀᴏᴜᴘꜱ", callback_data=f"auto_panel|allchats|{page}"),
            InlineKeyboardButton("📚 ᴀʟʟ ᴄᴍᴅꜱ", callback_data="auto_panel|hub|auto"),
        ],
    ]
    if page == 0:
        rows.extend(
            [
                [
                    InlineKeyboardButton(f"{_badge(status['autoplay'])} ᴀᴜᴛᴏᴘʟᴀʏ", callback_data="auto_panel|tog|autoplay|0"),
                    InlineKeyboardButton(f"{_badge(status['autodj'])} ᴀᴜᴛᴏᴅᴊ", callback_data="auto_panel|tog|autodj|0"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autolyrics'])} ᴀᴜᴛᴏʟʀᴄ", callback_data="auto_panel|tog|autolyrics|0"),
                    InlineKeyboardButton(f"{_badge(status['autolevel'])} ʟᴇᴠᴇʟᴇʀ", callback_data="auto_panel|tog|autolevel|0"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autotrim'])} ᴛʀɪᴍ", callback_data="auto_panel|tog|autotrim|0"),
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
                    InlineKeyboardButton("🚀 ᴇɴɢɪɴᴇꜱ 2/2", callback_data="auto_panel|home|1"),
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
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autoprefetch'])} ᴘʀᴇꜰᴇᴛᴄʜ", callback_data="auto_panel|tog|autoprefetch|1"),
                    InlineKeyboardButton(f"{_badge(status['autocache'])} ᴛɢ-ᴄᴀᴄʜᴇ", callback_data="auto_panel|tog|autocache|1"),
                ],
                [
                    InlineKeyboardButton(f"{_badge(status['autoheal'])} ꜱᴇʟꜰ-ʜᴇᴀʟ", callback_data="auto_panel|tog|autoheal|1"),
                    InlineKeyboardButton(f"{_badge(status['autostorage'])} ᴄʟᴇᴀɴ", callback_data="auto_panel|tog|autostorage|1"),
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
                    InlineKeyboardButton("🔄 ᴜᴘᴅᴀᴛᴇ", callback_data="auto_panel|updnow|1"),
                    InlineKeyboardButton("📄 .ᴛxᴛ", callback_data="auto_panel|export|0"),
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
    return (
        "ᴄʜᴏᴏꜱᴇ ᴛʜᴇ ᴄᴀᴛᴇɢᴏʀʏ ᴛᴏ ᴠɪᴇᴡ ᴄᴏᴍᴍᴀɴᴅꜱ &amp; ᴜꜱᴀɢᴇ.\n"
        f"ᴛᴏᴛᴀʟ ᴄᴏᴍᴍᴀɴᴅꜱ : <code>{total}</code>\n\n"
        "ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅꜱ ᴄᴀɴ ʙᴇ ᴜꜱᴇᴅ ᴡɪᴛʜ : /"
    )


def _back_cb_for_origin(origin: str) -> str:
    if origin == "help":
        return "help_back_1"
    if origin == "auto":
        return "auto_panel|home|0"
    return "auto_panel|to_start|0"


def _hub_markup(origin: str = "auto", *, is_sudo: bool = True) -> InlineKeyboardMarkup:
    org = origin if origin in ("auto", "help", "cmd", "start") else "auto"
    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(_CAT_ORDER), 3):
        rows.append(
            [
                InlineKeyboardButton(
                    COMMAND_CATEGORIES[key][0],
                    callback_data=f"auto_panel|cat|{key}|0|{org}",
                )
                for key in _CAT_ORDER[i : i + 3]
            ]
        )
    if is_sudo:
        rows.append(
            [
                InlineKeyboardButton("🎛️ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ", callback_data="auto_panel|home|0"),
                InlineKeyboardButton("📄 .ᴛxᴛ", callback_data="auto_panel|export|0"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data=_back_cb_for_origin(org)),
            InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def _render_category_page(
    cat_key: str,
    page: int,
    origin: str = "auto",
    *,
    is_sudo: bool = True,
) -> tuple[str, InlineKeyboardMarkup]:
    key = cat_key if cat_key in COMMAND_CATEGORIES else _CAT_ORDER[0]
    org = origin if origin in ("auto", "help", "cmd", "start") else "auto"
    title, items = COMMAND_CATEGORIES[key]
    total_pages = max(1, (len(items) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page_idx = max(0, min(total_pages - 1, page))
    chunk = items[page_idx * _PAGE_SIZE : (page_idx + 1) * _PAGE_SIZE]

    lines = [
        f"<b><u>{title} ᴄᴏᴍᴍᴀɴᴅꜱ :</u></b> [<code>{page_idx + 1}/{total_pages}</code>]\n"
    ]
    for sig, desc in chunk:
        sc_sig = html.escape(to_small_caps(sig))
        sc_desc = html.escape(to_small_caps(desc))
        lines.append(f"• {sc_sig} : {sc_desc}.")

    rows: list[list[InlineKeyboardButton]] = []
    if total_pages > 1:
        prev_p = (page_idx - 1) % total_pages
        next_p = (page_idx + 1) % total_pages
        rows.append(
            [
                InlineKeyboardButton("◀️ ᴘʀᴇᴠ", callback_data=f"auto_panel|cat|{key}|{prev_p}|{org}"),
                InlineKeyboardButton(f"{page_idx + 1}/{total_pages}", callback_data="GetTimer"),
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
    bottom = [InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data=f"auto_panel|hub|{org}")]
    if is_sudo:
        bottom.append(InlineKeyboardButton("🎛️ ᴀᴜᴛᴏ", callback_data="auto_panel|home|0"))
    bottom.append(InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="auto_panel|close|0"))
    rows.append(bottom)
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _build_export_txt() -> str:
    out = [f"ANNIE X MUSIC — COMPLETE COMMAND DIRECTORY ({_total_command_triggers()} TRIGGERS)", "=" * 72, ""]
    for key in _CAT_ORDER:
        title, items = COMMAND_CATEGORIES[key]
        out.append(f"[{title}]")
        for sig, desc in items:
            out.append(f"  {sig} : {desc}")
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
        "autostorage": (is_autostorage, set_autostorage, "ᴄʟᴇᴀɴ"),
        "autobackup": (is_autobackup, set_autobackup, "ʙᴀᴄᴋᴜᴘ"),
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
    from pyrogram.errors import MessageNotModified

    msg = cb.message
    if msg and (msg.photo or msg.video):
        if len(text) <= 1024:
            try:
                await msg.edit_caption(caption=text, parse_mode=ParseMode.HTML, reply_markup=markup)
                return
            except MessageNotModified:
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


@app.on_message(filters.command(["auto", "autopilot"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def cmd_owner_auto(_, message: Message):
    """Open Owner Zero-Touch Auto-Pilot Control Panel (redirects non-sudoers cleanly to /allcmds)."""
    uid = message.from_user.id if message.from_user else 0
    if uid not in SUDOERS:
        return await message.reply_text(
            "⛔ <b>ᴏɴʟʏ ʙᴏᴛ ᴏᴡɴᴇʀ / ꜱᴜᴅᴏᴇʀꜱ ᴄᴀɴ ᴄᴏɴᴛʀᴏʟ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ.</b>\n"
            "ᴜꜱᴇ /allcmds ᴛᴏ ʙʀᴏᴡꜱᴇ ᴀʟʟ ᴏʀɢᴀɴɪᴢᴇᴅ ᴄᴏᴍᴍᴀɴᴅꜱ.",
            parse_mode=ParseMode.HTML,
        )
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    chat_id = message.chat.id if message.chat else 0
    is_group = chat_id < 0

    if arg in ("cmds", "commands", "list", "hub"):
        return await message.reply_text(
            _render_hub_html(),
            parse_mode=ParseMode.HTML,
            reply_markup=_hub_markup("auto", is_sudo=True),
        )

    if arg in ("all", "on", "enable", "1"):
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
    """Open the clean 3-column inline Command Directory."""
    uid = message.from_user.id if message.from_user else 0
    await message.reply_text(
        _render_hub_html(),
        parse_mode=ParseMode.HTML,
        reply_markup=_hub_markup("cmd", is_sudo=uid in SUDOERS),
    )


@app.on_callback_query(filters.regex(r"^auto_panel\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_owner_auto_panel(_, cb: CallbackQuery):
    parts = (cb.data or "").split("|")
    action = parts[1] if len(parts) > 1 else "home"
    uid = cb.from_user.id if cb.from_user else 0
    is_sudo = uid in SUDOERS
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
        if is_priv:
            txt = _["start_2"].format(u_mention, app.mention)
        else:
            import time
            from AnnieXMedia.misc import _boot_
            from AnnieXMedia.utils.formatters import get_readable_time

            txt = _["start_1"].format(app.mention, get_readable_time(max(1, int(time.time() - _boot_))))
        await _edit_or_send_panel(cb, txt, InlineKeyboardMarkup(out))
        return

    if action == "back_cmd":
        await cb.answer()
        if is_sudo:
            status = await _collect_status(chat_id)
            await _edit_or_send_panel(
                cb,
                _render_dashboard_html(status, chat_title, page=0),
                _dashboard_markup(status, page=0),
            )
        else:
            await _edit_or_send_panel(cb, _render_hub_html(), _hub_markup("cmd", is_sudo=False))
        return

    if action == "hub":
        origin = parts[2] if len(parts) > 2 else "auto"
        await cb.answer()
        await _edit_or_send_panel(cb, _render_hub_html(), _hub_markup(origin, is_sudo=is_sudo))
        return

    if action == "cat":
        cat_key = parts[2] if len(parts) > 2 else _CAT_ORDER[0]
        try:
            page = int(parts[3]) if len(parts) > 3 else 0
        except ValueError:
            page = 0
        origin = parts[4] if len(parts) > 4 else "auto"
        text, markup = _render_category_page(cat_key, page, origin, is_sudo=is_sudo)
        await cb.answer()
        await _edit_or_send_panel(cb, text, markup)
        return

    if not is_sudo:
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
        if is_group:
            await set_all_chat_auto(chat_id, True)
            with contextlib.suppress(Exception):
                if await is_active_chat(chat_id):
                    await StreamController.apply_audio_settings(chat_id, autolevel=True, trim=True)
            toast = "⚡ ɢʀᴏᴜᴘ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴏɴ!"
        else:
            await set_all_global_auto(True)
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
