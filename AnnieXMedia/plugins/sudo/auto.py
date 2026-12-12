# Authored By Certified Coders © 2025
"""Owner Auto-Pilot Control Panel & Dynamic Complete Command Directory (/auto, /autopilot, /allcmds)."""
import contextlib
import html
import os
import tempfile
from typing import Dict, List, Tuple

from pyrogram import filters
from pyrogram.enums import ChatType, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.call import StreamController, chat_audio_flags
from AnnieXMedia.core.self_heal import health_state
from AnnieXMedia.misc import SUDOERS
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
    get_video_quality,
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
    set_autodj,
    set_autolevel,
    set_autolyrics,
    set_autotrim,
    set_clean_mode,
    set_clean_player,
    set_video_quality,
    set_welcome_song,
)
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS, OWNER_ID

# Structured complete command catalog grouped cleanly for pagination & export
_COMMAND_CATALOG: tuple[tuple[str, str, list[tuple[str, str]]], ...] = (
    (
        "music",
        "🎵 Music & Streaming",
        [
            ("/play · /vplay", "Stream song/URL as audio or video in VC"),
            ("/playforce · /vplayforce", "Interrupt & play song immediately"),
            ("/cplay · /cvplay (+force)", "Stream audio/video to linked channel VC"),
            ("/dedicate · /vdedicate · /cdedicate", "Dedicate a song with note to a member"),
            ("/confess · /secretplay · /crushsong", "Send anonymous song confession (group or PM)"),
            ("/radio · /vibes [station]", "Tune Vibe Radio (lofi/retro/phonk/sad/party/punjabi)"),
            ("/gadd · /gplaylist · /gplay · /gremove", "Collaborative group shared playlist"),
            ("/importplaylist · /playplaylist · /mylist", "Import Spotify/YT & play saved library"),
            ("/save · /bookmark · /favs · /saved", "1-tap bookmark current VC song & view library"),
            ("/similar [1-5] · /morelikethis", "Queue similar vibe songs from active track"),
            ("/roulette [mood] · /mysteryplay", "Mystery hidden song game (+25 XP guess)"),
            ("/findsong · /identify · /voiceplay", "Identify song from audio, voice, or lyric hint"),
            ("/channelplay [id|linked|disable]", "Link/unlink channel for cplay mode"),
            ("/playmode · /mode", "Configure Direct/Inline & Admin/Everyone play rules"),
        ],
    ),
    (
        "vc",
        "🎛️ VC, Studio FX & Queue",
        [
            ("/pause · /resume · /cpause · /cresume", "Pause or resume Voice Chat playback"),
            ("/skip · /next · /voteskip (+c)", "Skip track or start democratic Vote-to-Skip"),
            ("/stop · /end · /cstop · /cend", "Stop Voice Chat & clear queue"),
            ("/seek · /seekback (+c) <sec>", "Seek forward or backward in active track"),
            ("/speed · /slow · /playback (+c)", "Adjust playback speed (0.5x – 2.0x)"),
            ("/volume · /vol (+c) <10-200>", "Adjust VC output volume %"),
            ("/bass · /8d · /lofi · /vocal", "Studio DSP audio FX presets (+c)"),
            ("/karaoke · /vocaloff · /concert · /chipmunk · /vaporwave", "Vocal remover, 3D hall, pitch & vaporwave FX"),
            ("/slowed · /nightcore · /normal · /resetfx", "Slowed reverb, nightcore & flat reset (+c)"),
            ("/playnext · /vplaynext (+c)", "Insert track at #1 Up Next in queue"),
            ("/remove · /move · /jump (+c)", "Remove, reorder, or jump to queued track"),
            ("/shuffle · /loop · /queue · /player (+c)", "Shuffle, repeat loop, inspect queue & player"),
            ("/clip [mm:ss] [sec] · /ringtone", "Cut 5-30s MP3 ringtone clip from VC audio"),
            ("/livecaption [on|off] · /lrc", "Synced in-chat live lyrics ticker"),
            ("/sleeptimer · /247 (+c) · /vquality", "Auto-stop timer, 24/7 mode & 480p/720p quality"),
        ],
    ),
    (
        "social",
        "🧬 Social, Trivia & Focus",
        [
            ("/vibe · /like · /toptracks · /charts", "Like active track & view group Hit Charts"),
            ("/wrapped · /mywrapped", "Group & personal Music Wrapped stats"),
            ("/musicdna · /aura · /myaura", "Generate visual Music DNA & Aura card"),
            ("/npcard · /storycard", "Generate 9:16 Now Playing QR Story Card"),
            ("/quests · /dailyquests", "Daily music & arcade XP quests"),
            ("/twin · /musictwin · /djboard", "Music compatibility & group Top DJs leaderboard"),
            ("/songbattle · /lyricquiz · /quiz", "Song voting battle, Finish-the-Lyric & Music Quiz"),
            ("/ambient · /pomodoro · /study", "Focus soundscapes & Pomodoro study timer"),
            ("/lyrics · /song · /dl · /artist", "Fetch lyrics, download MP3/MP4 & artist hits"),
            ("/partytime · /partylink · /unpartylink", "Scheduled group parties & cross-group VC mirror"),
        ],
    ),
    (
        "games",
        "🎮 Mini App, Arcade & Fun",
        [
            ("/app · /webapp · /miniapp", "Launch Velvet Aurora Music Mini App"),
            ("/game · /arcade · /chess · /ludo · /tetris · /wordle · /ttt · /shooter · /stack", "Open 13-in-1 Neon Arcade games"),
            ("/challenge · /arcadebattle", "Post interactive Neon Arcade group challenge"),
            ("/rps · /wordchain · /antakshari · /stopwordchain", "In-chat RPS & Word Chain Antakshari"),
            ("/truth · /dare · /couple · /love · /wish · /cute", "Truth/Dare, couples match & fun meters"),
            ("/bored · /imposter · /meme · /waifu", "Random boredom buster, imposter & memes"),
            ("/q · /kang · /mmf · /stickerid · /stdl · /packkang", "Quotly, sticker kang, memeify & pack tools"),
            ("/tts · /voices · /voiceall · /extract", "AI Edge-TTS voice generator & video audio extract"),
        ],
    ),
    (
        "admin",
        "🛡️ Group Admin & Moderation",
        [
            ("/autolevel · /autotrim · /autolyrics · /blockword", "Auto loudness, intro trim, live lyrics & blocklist"),
            ("/autodj · /cleanmode · /cleanplayer · /welcomesong", "AI DJ voice, spam filter, single-card & VC greet"),
            ("/blockword · /unblockword", "Manage group blocked words/artists list"),
            ("/fairqueue · /requestmode · /djmode (+c)", "Queue limit/user & admin request approval gate"),
            ("/auth · /unauth · /authlist · /settings", "Authorize VC controllers & open group settings"),
            ("/vcinfo · /user · /reload · /reboot", "VC participants, CSV/TXT member export, reset"),
            ("/ban · /unban · /tban · /dban · /sban · /kick · /kickme", "User ban, timed/silent ban & kick actions"),
            ("/mute · /unmute · /tmute · /purge · /spurge · /del · /deleteall", "Mute, timed mute & bulk message deletion"),
            ("/promote · /fullpromote · /demote · /tempadmin · /zombies", "Promote/demote admins & clean deleted accounts"),
            ("/pin · /unpin · /settitle · /setphoto · /setdescription · /welcome", "Group profile, pins & welcome card controls"),
            ("/tagall · /utag · /cancel · /gmtag · /gntag · /shayari", "Member mentions, greetings & tag stop"),
            ("/admins · /bots · /link · /givelink · /lang · /id · /info", "Staff list, invite link, language & user info"),
        ],
    ),
    (
        "tools",
        "🧰 Utility & Network Tools",
        [
            ("/upscale · /getdraw · /rmbg", "AI image upscale, generation & background remover"),
            ("/tr <lang> · /short · /unshort · /qr", "Translator, URL shortener/expander & QR generator"),
            ("/write · /font · /fonts · /day", "Handwriting sheet, fancy fonts & day lookup"),
            ("/encode · /decode · /genpw · /phone", "Base/hex cipher, password generator & phone lookup"),
            ("/github · /allrepo · /pypi · /domain · /ip · /mongochk", "Dev repo/PyPI/DNS/Geo-IP & Mongo URI checker"),
            ("/anime · /movie · /weather · /tgm · /webdl", "Anime/TMDB/Weather, Telegraph upload & web fetch"),
            ("/ping · /stats · /bug · /repo · /help · /start", "Bot latency, stats, bug report & menus"),
        ],
    ),
    (
        "owner",
        "👑 Owner & Auto-Pilot System",
        [
            ("/auto · /autopilot · /allcmds [on|off|allon|all]", "Master Auto-Pilot toggles & complete command directory"),
            ("/autoend [enable|disable]", "Global idle empty-VC auto-leave"),
            ("/autoupdate [on|off|now]", "Idle-safe upstream git pull & restart"),
            ("/selfheal · /storage · /cleanstorage", "Self-heal watchdog metrics & RAM/disk pruner"),
            ("/backup · /restore · /eval · /sh", "MongoDB/media backup & owner shell/eval tools"),
            ("/addsudo · /delsudo · /sudolist · /delallsudo", "Manage bot SUDOERS"),
            ("/maintenance · /logger · /setmenubutton", "Maintenance mode, play logger & Mini App button"),
            ("/broadcast · /post · /restart · /update · /getlog", "Global broadcast, git update, logs & restart"),
            ("/gban · /ungban · /gbannedusers · /blchat · /whitelistchat · /block", "Global user bans & chat/user blocklists"),
            ("/activevc · /activev · /ac · /botschk · /setcookies · /cookiestatus", "Live VC monitor, YT cookies & assistant management"),
            ("/userbotjoin · /userbotleave · .leaveall · /leavegroup", "Assistant join/leave & group exit controls"),
        ],
    ),
)


def _is_owner_or_sudo(user_id: int) -> bool:
    return bool(user_id and (user_id == OWNER_ID or user_id in SUDOERS))


def _discover_live_commands() -> List[str]:
    """Collect every CommandFilter command string currently registered on `app`."""
    found: List[str] = []
    seen = set()
    groups = getattr(getattr(app, "dispatcher", None), "groups", None) or {}
    for handlers in groups.values():
        for h in handlers:
            flt = getattr(h, "filters", None)
            stack = [flt]
            while stack:
                cur = stack.pop()
                if cur is None:
                    continue
                cmds = getattr(cur, "commands", None)
                if cmds:
                    for c in cmds:
                        tok = str(c).strip().lower()
                        if tok and tok not in seen:
                            seen.add(tok)
                            found.append(tok)
                for attr in ("base", "other"):
                    sub = getattr(cur, attr, None)
                    if sub is not None:
                        stack.append(sub)
    return sorted(found)


def _catalog_tokens() -> set[str]:
    known = set()
    for _k, _title, entries in _COMMAND_CATALOG:
        for cmd_str, _desc in entries:
            for part in cmd_str.replace("(", " ").replace(")", " ").replace("+", " ").replace("·", " ").split():
                if part.startswith("/"):
                    known.add(part[1:].lower())
    return known


async def _gather_auto_status(chat_id: int) -> Dict[str, object]:
    """Read live state of every automatic engine for dashboard rendering."""
    is_group = chat_id < 0
    return {
        "autoend": await is_autoend(),
        "autoupdate": await is_autoupdate(),
        "logger": await is_on_off(2),
        "healed": int(health_state.get("auto_healed_errors") or 0),
        "autoplay": await is_autoplay(chat_id) if is_group else True,
        "autolevel": await is_autolevel(chat_id) if is_group else True,
        "autotrim": await is_autotrim(chat_id) if is_group else True,
        "clean_mode": await is_clean_mode(chat_id) if is_group else True,
        "clean_player": await is_clean_player(chat_id) if is_group else True,
        "welcome_song": await is_welcome_song(chat_id) if is_group else True,
        "autodj": await is_autodj(chat_id) if is_group else True,
        "autolyrics": await is_autolyrics(chat_id) if is_group else True,
        "vquality": await get_video_quality(chat_id) if is_group else "auto",
        "is_group": is_group,
    }


def _badge(v: object) -> str:
    return "✅" if v else "⛔"


def _compact_command_digest() -> str:
    """Build a compact categorized index of every command fitting cleanly inside /auto."""
    lines = ["<b>📜 ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅs ʟɪsᴛ :</b>"]
    for _k, title, items in _COMMAND_CATALOG:
        tokens: List[str] = []
        for cmd_str, _desc in items:
            first_slash = cmd_str.split()[0].split("·")[0].strip()
            for part in cmd_str.replace("(", " ").replace(")", " ").replace("+", " ").replace("·", " ").split():
                if part.startswith("/") and part not in tokens:
                    tokens.append(part)
            if first_slash.startswith("/") and first_slash not in tokens:
                tokens.append(first_slash)
        lines.append(f"<b>{html.escape(title)} :</b> <code>{html.escape(' '.join(tokens))}</code>")
    extras = [c for c in _discover_live_commands() if c not in _catalog_tokens()]
    if extras:
        lines.append(f"<b>➕ Extras :</b> <code>{html.escape(' '.join('/' + c for c in extras[:30]))}</code>")
    return "\n".join(lines)


def _build_auto_home(chat_id: int, status: Dict[str, object]) -> Tuple[str, InlineKeyboardMarkup]:
    live_cmds = _discover_live_commands()
    scope_lbl = f"Group <code>{chat_id}</code>" if status["is_group"] else "Global / PM Scope"
    header = (
        f"🤖 <b>ᴀɴɴɪᴇ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ &amp; ᴄᴏᴍᴍᴀɴᴅ ᴄᴇɴᴛᴇʀ</b>\n"
        f"• <b>sᴄᴏᴘᴇ :</b> {scope_lbl} · <b>ʜᴇᴀʟs :</b> <code>{status['healed']}</code> · "
        f"<b>ᴄᴍᴅs :</b> <code>{len(live_cmds)}</code>\n\n"
        "<b>🌐 ɢʟᴏʙᴀʟ &amp; ᴠᴄ ᴀᴜᴛᴏᴍᴀᴛɪᴏɴ</b>\n"
        f"• {_badge(status['autoend'])} <code>AutoEnd</code> · "
        f"{_badge(status['autoplay'])} <code>AutoPlay</code> · "
        f"{_badge(status['autolevel'])} <code>AutoLevel</code> · "
        f"{_badge(status['autotrim'])} <code>AutoTrim</code>\n"
        f"• {_badge(status['autodj'])} <code>AutoDJ</code> · "
        f"{_badge(status['autolyrics'])} <code>AutoLRC</code> · "
        f"{_badge(status['clean_mode'])} <code>CleanFilter</code> · "
        f"{_badge(status['clean_player'])} <code>CleanCard</code>\n"
        f"• {_badge(status['welcome_song'])} <code>WelcomeVC</code> · "
        f"{_badge(status['logger'])} <code>Logger</code> · "
        f"{_badge(status['autoupdate'])} <code>AutoUpdate</code> · "
        f"🎬 <code>{status['vquality']}</code>\n\n"
    )
    digest = _compact_command_digest()
    footer = "\n\n<i>💡 Tap category buttons below for detailed usage, toggle auto modes, or export .TXT.</i>"
    txt = (header + digest + footer)[:4050]

    kb = [
        [
            InlineKeyboardButton("⚡ All Chat Auto ON", callback_data="auto_panel|tog|all_on"),
            InlineKeyboardButton("🌐 All Groups ON", callback_data="auto_panel|tog|global_on"),
            InlineKeyboardButton("⏸ Chat Auto OFF", callback_data="auto_panel|tog|grp_off"),
        ],
        [
            InlineKeyboardButton(f"{_badge(status['autoend'])} AutoEnd", callback_data="auto_panel|tog|autoend"),
            InlineKeyboardButton(f"{_badge(status['autoplay'])} AutoPlay", callback_data="auto_panel|tog|autoplay"),
            InlineKeyboardButton(f"{_badge(status['autodj'])} AutoDJ", callback_data="auto_panel|tog|autodj"),
            InlineKeyboardButton(f"{_badge(status['autolyrics'])} AutoLRC", callback_data="auto_panel|tog|autolyrics"),
        ],
        [
            InlineKeyboardButton(f"{_badge(status['autolevel'])} Level", callback_data="auto_panel|tog|autolevel"),
            InlineKeyboardButton(f"{_badge(status['autotrim'])} Trim", callback_data="auto_panel|tog|autotrim"),
            InlineKeyboardButton(f"{_badge(status['clean_mode'])} Filter", callback_data="auto_panel|tog|cleanmode"),
            InlineKeyboardButton(f"{_badge(status['clean_player'])} SingleCard", callback_data="auto_panel|tog|cleanplayer"),
        ],
        [
            InlineKeyboardButton(f"{_badge(status['welcome_song'])} GreetVC", callback_data="auto_panel|tog|welcomesong"),
            InlineKeyboardButton(f"{_badge(status['autoupdate'])} AutoUpd", callback_data="auto_panel|tog|autoupdate"),
            InlineKeyboardButton(f"{_badge(status['logger'])} Logger", callback_data="auto_panel|tog|logger"),
        ],
        [
            InlineKeyboardButton("🎵 Music", callback_data="auto_panel|cat|music"),
            InlineKeyboardButton("🎛️ VC & FX", callback_data="auto_panel|cat|vc"),
            InlineKeyboardButton("🧬 Social", callback_data="auto_panel|cat|social"),
            InlineKeyboardButton("🎮 Arcade", callback_data="auto_panel|cat|games"),
        ],
        [
            InlineKeyboardButton("🛡️ Admin", callback_data="auto_panel|cat|admin"),
            InlineKeyboardButton("🧰 Tools", callback_data="auto_panel|cat|tools"),
            InlineKeyboardButton("👑 Owner", callback_data="auto_panel|cat|owner"),
        ],
        [
            InlineKeyboardButton("📜 Send Full List", callback_data="auto_panel|sendfull|0"),
            InlineKeyboardButton("📄 Export .TXT", callback_data="auto_panel|sendtxt|0"),
            InlineKeyboardButton("✖️ Close", callback_data="close"),
        ],
    ]
    return txt, InlineKeyboardMarkup(kb)


def _render_category_page(cat_key: str) -> Tuple[str, InlineKeyboardMarkup]:
    idx = 0
    for i, (k, _lbl, _items) in enumerate(_COMMAND_CATALOG):
        if k == cat_key:
            idx = i
            break
    k, title, items = _COMMAND_CATALOG[idx]
    lines = [f"<b>{html.escape(title)}</b> (<code>{idx + 1}/{len(_COMMAND_CATALOG)}</code>)\n"]
    for cmd_s, desc_s in items:
        lines.append(f"• <code>{html.escape(cmd_s)}</code>\n  <i>{html.escape(desc_s)}</i>")

    if k == "owner":
        extras = [c for c in _discover_live_commands() if c not in _catalog_tokens()]
        if extras:
            extra_str = " ".join(f"/{c}" for c in extras[:24])
            lines.append(f"\n<b>➕ Extra Registered Commands:</b>\n<code>{html.escape(extra_str)}</code>")

    prev_k = _COMMAND_CATALOG[(idx - 1) % len(_COMMAND_CATALOG)][0]
    next_k = _COMMAND_CATALOG[(idx + 1) % len(_COMMAND_CATALOG)][0]
    kb = [
        [
            InlineKeyboardButton("◀ Prev Category", callback_data=f"auto_panel|cat|{prev_k}"),
            InlineKeyboardButton("Next Category ▶", callback_data=f"auto_panel|cat|{next_k}"),
        ],
        [
            InlineKeyboardButton("🤖 Auto Panel", callback_data="auto_panel|home|0"),
            InlineKeyboardButton("📄 Export .TXT", callback_data="auto_panel|sendtxt|0"),
            InlineKeyboardButton("✖️ Close", callback_data="close"),
        ],
    ]
    return "\n".join(lines)[:4050], InlineKeyboardMarkup(kb)


def build_full_command_chunks() -> List[str]:
    """Format every catalogued & dynamically discovered command into <=3800-char HTML chunks."""
    chunks: List[str] = []
    cur_lines = ["📜 <b>ᴀɴɴɪᴇxᴍᴜsɪᴄ — ᴄᴏᴍᴘʟᴇᴛᴇ ᴄᴏᴍᴍᴀɴᴅ ʟɪsᴛ</b>\n"]
    cur_len = len(cur_lines[0])

    for _k, title, items in _COMMAND_CATALOG:
        block = [f"\n<b>{html.escape(title)}</b>"]
        for cmd_s, desc_s in items:
            block.append(f"• <code>{html.escape(cmd_s)}</code> — {html.escape(desc_s)}")
        block_txt = "\n".join(block)
        if cur_len + len(block_txt) > 3600:
            chunks.append("\n".join(cur_lines))
            cur_lines = [block_txt.lstrip("\n")]
            cur_len = len(cur_lines[0])
        else:
            cur_lines.append(block_txt)
            cur_len += len(block_txt)

    extras = [c for c in _discover_live_commands() if c not in _catalog_tokens()]
    if extras:
        extra_block = "\n<b>➕ Live Dispatcher Extras</b>\n<code>" + html.escape(
            "  ".join(f"/{c}" for c in extras)
        ) + "</code>"
        if cur_len + len(extra_block) > 3700:
            chunks.append("\n".join(cur_lines))
            cur_lines = [extra_block.lstrip("\n")]
        else:
            cur_lines.append(extra_block)

    if cur_lines:
        chunks.append("\n".join(cur_lines))
    return chunks


def _build_commands_txt_text() -> str:
    lines = ["AnnieXMusic — Complete Command & Auto-Pilot Reference", "=" * 54, ""]
    for _k, title, items in _COMMAND_CATALOG:
        lines.append(title)
        lines.append("-" * len(title))
        for cmd_s, desc_s in items:
            lines.append(f"  {cmd_s}  ->  {desc_s}")
        lines.append("")
    extras = [c for c in _discover_live_commands() if c not in _catalog_tokens()]
    if extras:
        lines.append("Live Discovered Extra Commands")
        lines.append("------------------------------")
        lines.append("  " + " ".join(f"/{c}" for c in extras))
        lines.append("")
    return "\n".join(lines)


@app.on_message(filters.command(["auto", "autopilot", "allcmds"]) & ~BANNED_USERS)
@capture_err
async def cmd_owner_auto(_, message: Message):
    """Owner Auto-Pilot control dashboard and full categorized command directory."""
    uid = message.from_user.id if message.from_user else 0
    if not _is_owner_or_sudo(uid):
        if message.chat.type == ChatType.PRIVATE:
            return await message.reply_text("🔒 <b>ᴏᴡɴᴇʀ / sᴜᴅᴏᴇʀs ᴏɴʟʏ.</b>", parse_mode=ParseMode.HTML)
        return

    cmd_used = (message.command[0] if message.command else "auto").lower()
    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    chat_id = message.chat.id

    if cmd_used == "allcmds" or arg in ("all", "list", "cmds", "commands"):
        for chunk in build_full_command_chunks():
            await message.reply_text(chunk, parse_mode=ParseMode.HTML)
        return

    if arg in ("on", "enable", "full"):
        await autoend_on()
        res = await set_all_chat_auto(chat_id, True) if chat_id < 0 else {"autoplay": True}
        if chat_id < 0:
            await set_video_quality(chat_id, "auto")
            chat_audio_flags.pop(chat_id, None)
            if await is_active_chat(chat_id):
                with contextlib.suppress(Exception):
                    await StreamController.apply_audio_settings(chat_id, autolevel=True, trim=True)
        await message.reply_text(
            "⚡ <b>ғᴜʟʟ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴇɴᴀʙʟᴇᴅ!</b>\n"
            f"• <b>ᴀᴄᴛɪᴠᴀᴛᴇᴅ :</b> <code>{len(res)} ᴘᴇʀ-ᴄʜᴀᴛ + ɢʟᴏʙᴀʟ ᴀᴜᴛᴏ-ᴇɴᴅ</code>\n"
            "<i>ᴜsᴇ</i> <code>/auto</code> <i>ᴛᴏ ᴄᴏɴғɪɢᴜʀᴇ ɪɴᴅɪᴠɪᴅᴜᴀʟ sᴡɪᴛᴄʜᴇs ᴏʀ ʙʀᴏᴡsᴇ ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅs.</i>",
            parse_mode=ParseMode.HTML,
        )
    elif arg in ("allon", "global", "globalon"):
        cnt = await enable_all_existing_chats_auto()
        await message.reply_text(
            f"🌐 <b>ɢʟᴏʙᴀʟ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴀᴘᴘʟɪᴇᴅ!</b>\n"
            f"• <b>ᴅʙ ʀᴇᴄᴏʀᴅs ᴜᴘᴅᴀᴛᴇᴅ :</b> <code>{cnt}</code>\n"
            "<i>ᴀʟʟ ɢʀᴏᴜᴘs &amp; ɴᴇᴡ ᴄʜᴀᴛs ɴᴏᴡ ʀᴜɴ ᴡɪᴛʜ ᴀᴜᴛᴏ-ᴍᴏᴅᴇ ᴏɴ!</i>",
            parse_mode=ParseMode.HTML,
        )
    elif arg in ("off", "disable"):
        if chat_id < 0:
            await set_all_chat_auto(chat_id, False)
            if await is_active_chat(chat_id):
                with contextlib.suppress(Exception):
                    await StreamController.apply_audio_settings(chat_id, autolevel=False, trim=False)
        else:
            await autoend_off()
        await message.reply_text("⏸️ <b>ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ ᴛᴏɢɢʟᴇs ᴘᴀᴜsᴇᴅ ғᴏʀ ᴛʜɪs sᴄᴏᴘᴇ.</b>", parse_mode=ParseMode.HTML)

    status = await _gather_auto_status(chat_id)
    txt, markup = _build_auto_home(chat_id, status)
    await message.reply_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)


@app.on_callback_query(filters.regex(r"^auto_panel\|") & ~BANNED_USERS)
@capture_callback_err
async def cb_owner_auto_panel(_, callback: CallbackQuery):
    if not callback.from_user or not callback.message or not callback.message.chat:
        return await callback.answer()
    if not _is_owner_or_sudo(callback.from_user.id):
        return await callback.answer("🔒 Owner / Sudoers only.", show_alert=True)

    parts = (callback.data or "").split("|")
    if len(parts) != 3:
        return await callback.answer()
    section, key = parts[1], parts[2]
    chat_id = callback.message.chat.id

    if section == "cat":
        await callback.answer()
        txt, markup = _render_category_page(key)
        with contextlib.suppress(Exception):
            await callback.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
        return

    if section == "sendfull":
        await callback.answer("Sending full command list...")
        for chunk in build_full_command_chunks():
            await app.send_message(chat_id, chunk, parse_mode=ParseMode.HTML)
        return

    if section == "sendtxt":
        await callback.answer("Exporting all_commands.txt...")
        fd, tmp_path = tempfile.mkstemp(prefix="annie_cmds_", suffix=".txt")
        os.close(fd)
        try:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                fh.write(_build_commands_txt_text())
            await app.send_document(
                chat_id,
                document=tmp_path,
                file_name="AnnieXMusic_All_Commands.txt",
                caption="📄 <b>ᴄᴏᴍᴘʟᴇᴛᴇ ᴄᴏᴍᴍᴀɴᴅ ᴅɪʀᴇᴄᴛᴏʀʏ</b>",
                parse_mode=ParseMode.HTML,
            )
        finally:
            if os.path.isfile(tmp_path):
                with contextlib.suppress(OSError):
                    os.remove(tmp_path)
        return

    if section == "tog":
        is_grp = chat_id < 0
        toast = "Updated!"
        if key == "all_on":
            await autoend_on()
            if is_grp:
                await set_all_chat_auto(chat_id, True)
                await set_video_quality(chat_id, "auto")
                if await is_active_chat(chat_id):
                    with contextlib.suppress(Exception):
                        await StreamController.apply_audio_settings(chat_id, autolevel=True, trim=True)
            toast = "⚡ All Auto Enabled!"
        elif key == "global_on":
            n = await enable_all_existing_chats_auto()
            toast = f"🌐 Global Auto ON ({n} docs)"
        elif key == "grp_off":
            if is_grp:
                await set_all_chat_auto(chat_id, False)
                if await is_active_chat(chat_id):
                    with contextlib.suppress(Exception):
                        await StreamController.apply_audio_settings(chat_id, autolevel=False, trim=False)
                toast = "⏸ Group Auto OFF"
            else:
                toast = "Run in a group for chat toggles"
        elif key == "autoend":
            if await is_autoend():
                await autoend_off()
                toast = "AutoEnd: OFF"
            else:
                await autoend_on()
                toast = "AutoEnd: ON"
        elif key == "autoupdate":
            if await is_autoupdate():
                await autoupdate_off()
                toast = "Idle Git AutoUpdate: OFF"
            else:
                await autoupdate_on()
                toast = "Idle Git AutoUpdate: ON"
        elif key == "logger":
            if await is_on_off(2):
                await add_off(2)
                toast = "Play Logger: OFF"
            else:
                await add_on(2)
                toast = "Play Logger: ON"
        elif is_grp:
            if key == "autoplay":
                if await is_autoplay(chat_id):
                    await autoplay_off(chat_id)
                    toast = "AutoPlay: OFF"
                else:
                    await autoplay_on(chat_id)
                    toast = "AutoPlay: ON"
            elif key == "autolevel":
                nv = not await is_autolevel(chat_id)
                await set_autolevel(chat_id, nv)
                if await is_active_chat(chat_id):
                    with contextlib.suppress(Exception):
                        await StreamController.apply_audio_settings(chat_id, autolevel=nv)
                toast = f"AutoLevel: {'ON' if nv else 'OFF'}"
            elif key == "autotrim":
                nv = not await is_autotrim(chat_id)
                await set_autotrim(chat_id, nv)
                if await is_active_chat(chat_id):
                    with contextlib.suppress(Exception):
                        await StreamController.apply_audio_settings(chat_id, trim=nv)
                toast = f"AutoTrim: {'ON' if nv else 'OFF'}"
            elif key == "cleanmode":
                nv = not await is_clean_mode(chat_id)
                await set_clean_mode(chat_id, nv)
                toast = f"CleanFilter: {'ON' if nv else 'OFF'}"
            elif key == "cleanplayer":
                nv = not await is_clean_player(chat_id)
                await set_clean_player(chat_id, nv)
                toast = f"CleanPlayer: {'ON' if nv else 'OFF'}"
            elif key == "autodj":
                nv = not await is_autodj(chat_id)
                await set_autodj(chat_id, nv)
                toast = f"AutoDJ: {'ON' if nv else 'OFF'}"
            elif key == "welcomesong":
                nv = not await is_welcome_song(chat_id)
                await set_welcome_song(chat_id, nv)
                toast = f"WelcomeVC: {'ON' if nv else 'OFF'}"
            elif key == "autolyrics":
                nv = not await is_autolyrics(chat_id)
                await set_autolyrics(chat_id, nv)
                toast = f"AutoLyrics: {'ON' if nv else 'OFF'}"
        else:
            toast = "Open /auto inside a group to toggle group features!"
        await callback.answer(toast)
    else:
        await callback.answer()

    status = await _gather_auto_status(chat_id)
    txt, markup = _build_auto_home(chat_id, status)
    with contextlib.suppress(Exception):
        await callback.edit_message_text(txt, parse_mode=ParseMode.HTML, reply_markup=markup)
