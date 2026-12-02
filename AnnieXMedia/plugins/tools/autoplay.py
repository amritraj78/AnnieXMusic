# Authored By Certified Coders © 2025
"""Smart Autoplay Radio toggle and Self-Healing / Cache telemetry commands."""
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.self_heal import (
    check_and_run_auto_update_now,
    get_health_snapshot,
    run_heal_cycle,
)
from AnnieXMedia.core.track_cache import stats as cache_stats, track_cachedb
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.downloader import get_yt_bot_cooldown_sec, waterfall_stats
from AnnieXMedia.utils.database import (
    autoupdate_off,
    autoupdate_on,
    autoplay_off,
    autoplay_on,
    is_autoupdate,
    is_autoplay,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS


@app.on_message(filters.command(["autoplay", "radio"]) & filters.group & ~BANNED_USERS)
@language
async def cmd_autoplay(_, message: Message, _lang):
    """Toggle Smart Autoplay Radio on/off for the current group."""
    uid = message.from_user.id if message.from_user else 0
    if not uid:
        return await message.reply_text(_lang["general_3"])

    if uid not in SUDOERS:
        member = await app.get_chat_member(message.chat.id, uid)
        if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
            return await message.reply_text(_lang["admin_14"], reply_markup=close_markup(_lang))

    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    current = await is_autoplay(message.chat.id)
    if arg in ("on", "enable", "1", "yes"):
        await autoplay_on(message.chat.id)
        new_state = True
    elif arg in ("off", "disable", "0", "no"):
        await autoplay_off(message.chat.id)
        new_state = False
    else:
        if current:
            await autoplay_off(message.chat.id)
            new_state = False
        else:
            await autoplay_on(message.chat.id)
            new_state = True

    status_lbl = "✅ **Enabled**" if new_state else "⛔ **Disabled**"
    await message.reply_text(
        f"📻 **Smart Autoplay Radio:** {status_lbl}\n\n"
        f"{'When the queue ends, similar songs will play automatically.' if new_state else 'Bot will leave the Voice Chat after the queue finishes.'}",
        reply_markup=close_markup(_lang),
    )


@app.on_message(filters.command(["selfheal", "heal", "cachestats"]) & SUDOERS)
async def cmd_selfheal(_, message: Message):
    """Display live Self-Healing Watchdog metrics and Telegram Track Cache stats (trigger check if `now`)."""
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    if arg in ("now", "run", "fix"):
        await run_heal_cycle()

    snap = get_health_snapshot()
    try:
        cached_total = await track_cachedb.count_documents({})
    except Exception:
        cached_total = 0
    try:
        auto_upd = await is_autoupdate()
    except Exception:
        auto_upd = False

    last_err = str(snap.get("last_error") or "").replace("`", "'")
    last_src = str(snap.get("last_error_source") or "runtime").replace("`", "'")
    err_line = f"• **Last Error:** `{last_src}: {last_err}`\n" if last_err else ""
    yt_cd = get_yt_bot_cooldown_sec()
    yt_shield = f"Bypass Active (`{yt_cd}s` left)" if yt_cd > 0 else "Ready"
    rescues = int(waterfall_stats.get("rescues") or 0)
    src_map = waterfall_stats.get("sources") or {}
    src_summary = ", ".join(f"{k}: {v}" for k, v in list(src_map.items())[:5]) or "None"

    await message.reply_text(
        "🛡️ **AnnieXMusic Self-Heal & Automation Telemetry**\n\n"
        f"• **Bot Connected:** `{'Yes' if snap['bot_connected'] else 'No'}`\n"
        f"• **MongoDB Healthy:** `{'Yes' if snap['db_ok'] else 'No'}`\n"
        f"• **Assistants Online:** `{snap['assistants_online']}`\n"
        f"• **Keep-Alive Ping OK:** `{'Yes' if snap['last_keepalive_ok'] else 'No'}`\n"
        f"• **Auto-Recoveries:** `{snap['recoveries']}` "
        f"(Ghost: `{snap['ghost_calls_healed']}`, Stalled: `{snap['stalled_calls_healed']}`, "
        f"Errors Healed: `{snap['auto_healed_errors']}`)\n"
        f"• **Idle Cleanups:** `{snap['idle_cleanups']}` | **RAM Pressure Cleanups:** `{snap['pressure_cleanups']}`\n"
        f"• **Container RAM:** `{snap['last_ram_pct']:.1f}%` (Free: `{snap.get('last_free_mb', 0):.0f}MB`, Process RSS: `{snap.get('last_rss_mb', 0):.0f}MB`)\n"
        f"• **Idle Auto-Update:** `{'On' if auto_upd else 'Off'}` (`{snap['auto_updates']}` applied)\n"
        f"• **YouTube Fallback Shield:** `{yt_shield}` | **Rescues:** `{rescues}` (`{src_summary}`)\n"
        f"• **Handled Async Errors:** `{snap['unhandled_errors']}`\n"
        f"{err_line}\n"
        "💾 **Telegram Track Cache (Sub-1s Play)**\n"
        f"• **Cached Mongo Tracks:** `{cached_total}`\n"
        f"• **Telegram CDN Hits:** `{cache_stats['tg_hits']}`\n"
        f"• **Local Disk Hits:** `{cache_stats['disk_hits']}`\n"
        f"• **Background Uploads:** `{cache_stats['uploads']}`\n\n"
        "_Tip: Run `/selfheal now` or `/autoupdate [on|off|now]`._",
    )


@app.on_message(filters.command(["autoupdate"]) & SUDOERS)
async def cmd_autoupdate(_, message: Message):
    """Enable, disable, or trigger idle-only autonomous upstream updates."""
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    if arg in ("on", "enable", "1", "yes"):
        await autoupdate_on()
        return await message.reply_text(
            "🔄 **Idle Auto-Update:** ✅ **Enabled**\n\n"
            "When zero voice chats are active, the bot will safely pull upstream updates, "
            "verify syntax, and cleanly restart itself."
        )
    if arg in ("off", "disable", "0", "no"):
        await autoupdate_off()
        return await message.reply_text("🔄 **Idle Auto-Update:** ⛔ **Disabled**")
    if arg in ("now", "run", "check"):
        wait = await message.reply_text("🔍 Checking upstream repository for updates...")
        status = await check_and_run_auto_update_now()
        return await wait.edit_text(status)

    current = await is_autoupdate()
    return await message.reply_text(
        f"🔄 **Idle Auto-Update:** `{'Enabled' if current else 'Disabled'}`\n\n"
        "Usage: `/autoupdate on`, `/autoupdate off`, or `/autoupdate now`"
    )
