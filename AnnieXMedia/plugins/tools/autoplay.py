# Authored By Certified Coders © 2025
"""Smart Autoplay Radio toggle and Self-Healing / Cache telemetry commands."""
import contextlib
import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from AnnieXMedia import app
from AnnieXMedia.core.self_heal import (
    backup_and_clean_storage,
    check_and_run_auto_update_now,
    format_storage_report,
    get_health_snapshot,
    run_heal_cycle,
    storage_alert_markup,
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
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS, OWNER_ID


@app.on_message(filters.command(["autoplay", "radio"]) & filters.group & ~BANNED_USERS)
@capture_err
@language
async def cmd_autoplay(_, message: Message, _lang):
    """Toggle Smart Autoplay Radio on/off for the current group."""
    uid = message.from_user.id if message.from_user else 0
    is_anon_admin = bool(message.sender_chat and message.sender_chat.id == message.chat.id)
    if not uid and not is_anon_admin:
        return await message.reply_text(_lang["general_3"])

    if not is_anon_admin and uid not in SUDOERS:
        try:
            member = await app.get_chat_member(message.chat.id, uid)
            if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                return await message.reply_text(_lang["admin_14"], reply_markup=close_markup(_lang))
        except Exception:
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

    status_lbl = "✅ <b>Enabled</b>" if new_state else "⛔ <b>Disabled</b>"
    await message.reply_text(
        f"📻 <b>Smart Autoplay Radio:</b> {status_lbl}\n\n"
        f"{'When the queue ends, similar songs will play automatically.' if new_state else 'Bot will leave the Voice Chat after the queue finishes.'}",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )


@app.on_message(
    filters.command(["selfheal", "heal", "cachestats"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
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

    last_err = html.escape(str(snap.get("last_error") or ""))
    last_src = html.escape(str(snap.get("last_error_source") or "runtime"))
    err_line = f"• <b>Last Error:</b> <code>{last_src}: {last_err}</code>\n" if last_err else ""
    yt_cd = get_yt_bot_cooldown_sec()
    yt_shield = f"Bypass Active (<code>{yt_cd}s</code> left)" if yt_cd > 0 else "Ready"
    rescues = int(waterfall_stats.get("rescues") or 0)
    src_map = waterfall_stats.get("sources") or {}
    src_summary = html.escape(", ".join(f"{k}: {v}" for k, v in list(src_map.items())[:5]) or "None")

    await message.reply_text(
        "🛡️ <b>AnnieXMusic Self-Heal &amp; Automation Telemetry</b>\n\n"
        f"• <b>Bot Connected:</b> <code>{'Yes' if snap['bot_connected'] else 'No'}</code>\n"
        f"• <b>MongoDB Healthy:</b> <code>{'Yes' if snap['db_ok'] else 'No'}</code>\n"
        f"• <b>Assistants Online:</b> <code>{snap['assistants_online']}</code>\n"
        f"• <b>Keep-Alive Ping OK:</b> <code>{'Yes' if snap['last_keepalive_ok'] else 'No'}</code>\n"
        f"• <b>Auto-Recoveries:</b> <code>{snap['recoveries']}</code> "
        f"(Ghost: <code>{snap['ghost_calls_healed']}</code>, Stalled: <code>{snap['stalled_calls_healed']}</code>, "
        f"Errors Healed: <code>{snap['auto_healed_errors']}</code>)\n"
        f"• <b>Idle Cleanups:</b> <code>{snap['idle_cleanups']}</code> | <b>RAM/Disk Cleanups:</b> <code>{snap['pressure_cleanups']}</code> (Full clean: <code>{snap.get('storage_cleanups', 0)}</code>)\n"
        f"• <b>Container Disk:</b> <code>{snap.get('last_disk_pct', 0.0):.1f}%</code> (Free: <code>{snap.get('last_disk_free_mb', 0.0):.0f}MB</code>, App Cache: <code>{snap.get('last_app_storage_mb', 0.0):.1f}MB</code>)\n"
        f"• <b>Container RAM:</b> <code>{snap['last_ram_pct']:.1f}%</code> (Free: <code>{snap.get('last_free_mb', 0):.0f}MB</code>, Process RSS: <code>{snap.get('last_rss_mb', 0):.0f}MB</code>)\n"
        f"• <b>Idle Auto-Update:</b> <code>{'On' if auto_upd else 'Off'}</code> (<code>{snap['auto_updates']}</code> applied)\n"
        f"• <b>YouTube Fallback Shield:</b> {yt_shield} | <b>Rescues:</b> <code>{rescues}</code> (<code>{src_summary}</code>)\n"
        f"• <b>Handled Async Errors:</b> <code>{snap['unhandled_errors']}</code>\n"
        f"{err_line}\n"
        "💾 <b>Telegram Track Cache (Sub-1s Play)</b>\n"
        f"• <b>Cached Mongo Tracks:</b> <code>{cached_total}</code>\n"
        f"• <b>Telegram CDN Hits:</b> <code>{cache_stats['tg_hits']}</code>\n"
        f"• <b>Local Disk Hits:</b> <code>{cache_stats['disk_hits']}</code>\n"
        f"• <b>Background Uploads:</b> <code>{cache_stats['uploads']}</code>\n\n"
        "<i>Tip: Run /selfheal now, /storage, or /cleanstorage now.</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=storage_alert_markup(),
    )


def _is_owner_or_sudo(uid: int) -> bool:
    return bool(uid and (uid == OWNER_ID or uid in SUDOERS))


def _format_clean_done_html(res: dict) -> str:
    bkp = res.get("backup") or {}
    cln = res.get("clean") or {}
    off = bkp.get("offloaded") or {}
    bef = res.get("before") or {}
    aft = res.get("after") or {}
    bkp_line = (
        f"✅ Uploaded to Group (<code>{bkp.get('collections', 0)}</code> DB collections, "
        f"<code>{off.get('uploaded', 0)}</code> new tracks cached to TG+Mongo)"
        if bkp.get("ok")
        else f"⚠️ Backup warning: <code>{html.escape(str(bkp.get('error') or 'skipped'))}</code>"
    )
    return (
        "✅ <b>Backup &amp; Storage Cleanup Completed</b>\n\n"
        f"• <b>Group + MongoDB Backup:</b> {bkp_line}\n"
        f"• <b>Local Files Cleaned:</b> <code>{cln.get('removed_files', 0)}</code> "
        f"(Active kept: <code>{cln.get('skipped_protected', 0)}</code>)\n"
        f"• <b>Freed Space:</b> <code>{res.get('freed_mb', 0.0):.2f}MB</code> | "
        f"<b>RAM Caches Trimmed:</b> <code>{res.get('trimmed_caches', 0)}</code>\n"
        f"• <b>Disk (ROM):</b> <code>{float(bef.get('disk_pct', 0.0)):.1f}%</code> → "
        f"<code>{float(aft.get('disk_pct', 0.0)):.1f}%</code> (<code>{float(aft.get('disk_free_mb', 0.0)):.0f}MB</code> free)\n"
        f"• <b>RAM:</b> <code>{float(bef.get('ram_pct', 0.0)):.1f}%</code> → "
        f"<code>{float(aft.get('ram_pct', 0.0)):.1f}%</code> (RSS: <code>{float(aft.get('rss_mb', 0.0)):.0f}MB</code>)"
    )


@app.on_message(
    filters.command(["storage", "cleanstorage"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cmd_storage(_, message: Message):
    """Show storage/RAM/cache panel with Backup & Clean button, or execute cleanup if `now`."""
    uid = message.from_user.id if message.from_user else 0
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    cmd_name = (message.command[0] or "").lower()
    if arg in ("now", "clean", "run") or cmd_name == "cleanstorage":
        wait = await message.reply_text(
            "💾 <b>Step 1/3: Backing up MongoDB &amp; offloading media caches to Telegram Group...</b>\n"
            "<i>Local storage will be cleaned automatically once backup finishes.</i>",
            parse_mode=ParseMode.HTML,
        )
        res = await backup_and_clean_storage(reason="manual_cmd", trigger_user_id=uid)
        return await wait.edit_text(
            _format_clean_done_html(res),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("🔄 Refresh Status", callback_data="sh_storage_stats"),
                        InlineKeyboardButton("❌ Close", callback_data="close"),
                    ]
                ]
            ),
        )

    txt = await format_storage_report()
    await message.reply_text(
        txt,
        parse_mode=ParseMode.HTML,
        reply_markup=storage_alert_markup(),
    )


@app.on_callback_query(filters.regex(r"^sh_backup_clean$") & ~BANNED_USERS)
@capture_callback_err
async def cb_backup_and_clean(_, callback: CallbackQuery):
    uid = callback.from_user.id if callback.from_user else 0
    if not _is_owner_or_sudo(uid):
        return await callback.answer("🚫 Only Owner or Sudoers can run storage backup & cleanup.", show_alert=True)
    with contextlib.suppress(Exception):
        await callback.answer("💾 Backing up to Group & cleaning storage...")
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            "💾 <b>Step 1/3: Backing up MongoDB &amp; uploading uncached media to Telegram Group...</b>\n"
            "<i>Please wait — local Koyeb storage will be cleaned right after backup completes.</i>",
            parse_mode=ParseMode.HTML,
        )
    res = await backup_and_clean_storage(reason="owner_button", trigger_user_id=uid)
    await callback.edit_message_text(
        _format_clean_done_html(res),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🔄 Refresh Status", callback_data="sh_storage_stats"),
                    InlineKeyboardButton("❌ Close", callback_data="close"),
                ]
            ]
        ),
    )


@app.on_callback_query(filters.regex(r"^sh_storage_stats$") & ~BANNED_USERS)
@capture_callback_err
async def cb_storage_stats(_, callback: CallbackQuery):
    uid = callback.from_user.id if callback.from_user else 0
    if not _is_owner_or_sudo(uid):
        return await callback.answer("🚫 Only Owner or Sudoers can inspect container telemetry.", show_alert=True)
    with contextlib.suppress(Exception):
        await callback.answer("🔄 Refreshed")
    txt = await format_storage_report()
    await callback.edit_message_text(
        txt,
        parse_mode=ParseMode.HTML,
        reply_markup=storage_alert_markup(),
    )


@app.on_message(
    filters.command(["autoupdate"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def cmd_autoupdate(_, message: Message):
    """Enable, disable, or trigger idle-only autonomous upstream updates."""
    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    if arg in ("on", "enable", "1", "yes"):
        await autoupdate_on()
        return await message.reply_text(
            "🔄 <b>Idle Auto-Update:</b> ✅ <b>Enabled</b>\n\n"
            "When zero voice chats are active, the bot will safely pull upstream updates, "
            "verify syntax, and cleanly restart itself.",
            parse_mode=ParseMode.HTML,
        )
    if arg in ("off", "disable", "0", "no"):
        await autoupdate_off()
        return await message.reply_text(
            "🔄 <b>Idle Auto-Update:</b> ⛔ <b>Disabled</b>",
            parse_mode=ParseMode.HTML,
        )
    if arg in ("now", "run", "check"):
        wait = await message.reply_text("🔍 Checking upstream repository for updates...")
        status = await check_and_run_auto_update_now()
        return await wait.edit_text(html.escape(str(status)), parse_mode=ParseMode.HTML)

    current = await is_autoupdate()
    return await message.reply_text(
        f"🔄 <b>Idle Auto-Update:</b> <code>{'Enabled' if current else 'Disabled'}</code>\n\n"
        "Usage: <code>/autoupdate on</code>, <code>/autoupdate off</code>, or <code>/autoupdate now</code>",
        parse_mode=ParseMode.HTML,
    )
