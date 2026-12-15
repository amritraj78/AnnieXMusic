# Authored By Certified Coders © 2025
"""Smart Autoplay Radio toggle and Self-Healing / Cache telemetry commands."""
import asyncio
import contextlib
import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ChatType, ParseMode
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
    get_global_auto_prefs,
    is_autoupdate,
    is_autoplay,
    set_global_auto_pref,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS, OWNER_ID


def _autoplay_text(new_state: bool, is_global: bool = False) -> str:
    scope = "ɢʟᴏʙᴀʟ ᴅᴇꜰᴀᴜʟᴛ" if is_global else "ɢʀᴏᴜᴘ"
    status_lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if new_state else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
    desc = (
        "ᴡʜᴇɴ ᴛʜᴇ ǫᴜᴇᴜᴇ ᴇɴᴅꜱ, ꜱɪᴍɪʟᴀʀ ꜱᴏɴɢꜱ ᴡɪʟʟ ᴘʟᴀʏ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ."
        if new_state
        else "ʙᴏᴛ ᴡɪʟʟ ꜱᴛᴏᴘ ᴀꜰᴛᴇʀ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ǫᴜᴇᴜᴇ ꜰɪɴɪꜱʜᴇꜱ."
    )
    return (
        f"📻 <b>ꜱᴍᴀʀᴛ ᴀᴜᴛᴏᴘʟᴀʏ ʀᴀᴅɪᴏ</b> (<code>{scope}</code>) : <code>{status_lbl}</code>\n\n"
        f"<i>{desc}</i>\n"
        "• <b>ᴜꜱᴀɢᴇ :</b> <code>/autoplay on</code> | <code>off</code>"
    )


def _autoplay_markup(cid: int, cur: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⚡ ᴇɴᴀʙʟᴇ", callback_data=f"aplay|{cid}|1"),
                InlineKeyboardButton("⛔ ᴅɪꜱᴀʙʟᴇᴅ" if not cur else "⏸ ᴅɪꜱᴀʙʟᴇ", callback_data=f"aplay|{cid}|0"),
            ],
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close"),
            ],
        ]
    )


@app.on_message(filters.command(["autoplay", "smartradio"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
@language
async def cmd_autoplay(_, message: Message, _lang):
    """Toggle Smart Autoplay Radio on/off for group or Global PM default."""
    uid = message.from_user.id if message.from_user else 0
    is_priv = bool(message.chat and message.chat.type == ChatType.PRIVATE)
    if is_priv:
        if uid not in SUDOERS:
            return await message.reply_text(
                "📻 <b>ꜱᴍᴀʀᴛ ᴀᴜᴛᴏᴘʟᴀʏ :</b> ᴜꜱᴇ ᴛʜɪꜱ ᴄᴏᴍᴍᴀɴᴅ ɪɴꜱɪᴅᴇ ᴀ ɢʀᴏᴜᴘ ᴄʜᴀᴛ.",
                parse_mode=ParseMode.HTML,
                reply_markup=close_markup(_lang),
            )
        arg = message.command[1].lower() if len(message.command or []) > 1 else ""
        if arg in ("on", "enable", "1", "yes"):
            cur = await set_global_auto_pref("autoplay", True)
        elif arg in ("off", "disable", "0", "no"):
            cur = await set_global_auto_pref("autoplay", False)
        else:
            gprefs = await get_global_auto_prefs()
            cur = bool(gprefs.get("autoplay", True))
        return await message.reply_text(
            _autoplay_text(cur, is_global=True),
            parse_mode=ParseMode.HTML,
            reply_markup=_autoplay_markup(0, cur),
        )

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
    elif not arg:
        new_state = current
    else:
        return await message.reply_text(
            "❌ ᴜꜱᴇ <code>/autoplay on</code> ᴏʀ <code>/autoplay off</code>.",
            parse_mode=ParseMode.HTML,
        )

    await message.reply_text(
        _autoplay_text(new_state, is_global=False),
        parse_mode=ParseMode.HTML,
        reply_markup=_autoplay_markup(message.chat.id, new_state),
    )


@app.on_callback_query(filters.regex(r"^aplay\|(-?\d+)\|(0|1)$") & ~BANNED_USERS)
@capture_callback_err
@language
async def cb_autoplay_toggle(_, cb: CallbackQuery, _lang):
    parts = cb.data.split("|")
    cid, target = int(parts[1]), parts[2] == "1"
    uid = cb.from_user.id if cb.from_user else 0
    if cid == 0:
        if uid not in SUDOERS:
            return await cb.answer("⛔ ᴏɴʟʏ ᴏᴡɴᴇʀ/ꜱᴜᴅᴏ ᴄᴀɴ ᴇᴅɪᴛ ɢʟᴏʙᴀʟ ᴅᴇꜰᴀᴜʟᴛꜱ.", show_alert=True)
        cur = await set_global_auto_pref("autoplay", target)
        is_global = True
    else:
        if not cb.message or not cb.message.chat:
            return await cb.answer()
        if uid not in SUDOERS and cb.message.chat.id != cid:
            return await cb.answer("⛔ ᴜɴᴀᴜᴛʜᴏʀɪᴢᴇᴅ ᴄʜᴀᴛ ᴛᴀʀɢᴇᴛ.", show_alert=True)
        if uid not in SUDOERS:
            if not uid:
                return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
            try:
                member = await app.get_chat_member(cid, uid)
                if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                    return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
            except Exception:
                return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
        if target:
            await autoplay_on(cid)
        else:
            await autoplay_off(cid)
        cur = target
        is_global = False
    await cb.answer(f"ᴀᴜᴛᴏᴘʟᴀʏ: {'ᴏɴ' if cur else 'ᴏꜰꜰ'}")
    with contextlib.suppress(Exception):
        await cb.edit_message_text(
            _autoplay_text(cur, is_global=is_global),
            parse_mode=ParseMode.HTML,
            reply_markup=_autoplay_markup(cid, cur),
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

    async def _safe_cached_total() -> int:
        try:
            return await track_cachedb.count_documents({})
        except Exception:
            return 0

    async def _safe_auto_upd() -> bool:
        try:
            return await is_autoupdate()
        except Exception:
            return False

    cached_total, auto_upd = await asyncio.gather(_safe_cached_total(), _safe_auto_upd())

    last_err = html.escape(str(snap.get("last_error") or ""))
    last_src = html.escape(str(snap.get("last_error_source") or "runtime"))
    err_line = f"• <b>ʟᴀsᴛ ᴇʀʀᴏʀ :</b> <code>{last_src}: {last_err}</code>\n" if last_err else ""
    yt_cd = get_yt_bot_cooldown_sec()
    yt_shield = f"ʙʏᴘᴀss ᴀᴄᴛɪᴠᴇ (<code>{yt_cd}s</code> ʟᴇғᴛ)" if yt_cd > 0 else "ʀᴇᴀᴅʏ"
    rescues = int(waterfall_stats.get("rescues") or 0)
    src_map = waterfall_stats.get("sources") or {}
    src_summary = html.escape(", ".join(f"{k}: {v}" for k, v in list(src_map.items())[:5]) or "ɴᴏɴᴇ")

    await message.reply_text(
        "🛡️ <b>ᴀɴɴɪᴇxᴍᴜsɪᴄ sᴇʟғ-ʜᴇᴀʟ &amp; ᴀᴜᴛᴏᴍᴀᴛɪᴏɴ ᴛᴇʟᴇᴍᴇᴛʀʏ</b>\n\n"
        f"• <b>ʙᴏᴛ ᴄᴏɴɴᴇᴄᴛᴇᴅ :</b> <code>{'ʏᴇs' if snap['bot_connected'] else 'ɴᴏ'}</code>\n"
        f"• <b>ᴍᴏɴɢᴏᴅʙ ʜᴇᴀʟᴛʜʏ :</b> <code>{'ʏᴇs' if snap['db_ok'] else 'ɴᴏ'}</code>\n"
        f"• <b>ᴀssɪsᴛᴀɴᴛs ᴏɴʟɪɴᴇ :</b> <code>{snap['assistants_online']}</code>\n"
        f"• <b>ᴋᴇᴇᴘ-ᴀʟɪᴠᴇ ᴘɪɴɢ ᴏᴋ :</b> <code>{'ʏᴇs' if snap['last_keepalive_ok'] else 'ɴᴏ'}</code>\n"
        f"• <b>ᴀᴜᴛᴏ-ʀᴇᴄᴏᴠᴇʀɪᴇs :</b> <code>{snap['recoveries']}</code> "
        f"(ɢʜᴏsᴛ : <code>{snap['ghost_calls_healed']}</code>, sᴛᴀʟʟᴇᴅ : <code>{snap['stalled_calls_healed']}</code>, "
        f"ᴇʀʀᴏʀs ʜᴇᴀʟᴇᴅ : <code>{snap['auto_healed_errors']}</code>)\n"
        f"• <b>ɪᴅʟᴇ ᴄʟᴇᴀɴᴜᴘs :</b> <code>{snap['idle_cleanups']}</code> | <b>ʀᴀᴍ/ᴅɪsᴋ ᴄʟᴇᴀɴᴜᴘs :</b> <code>{snap['pressure_cleanups']}</code> (ғᴜʟʟ ᴄʟᴇᴀɴ : <code>{snap.get('storage_cleanups', 0)}</code>)\n"
        f"• <b>ᴏᴠᴇʀʟᴀʏ ᴅɪsᴋ :</b> <code>{snap.get('last_disk_pct', 0.0):.1f}%</code> (ғʀᴇᴇ : <code>{snap.get('last_disk_free_mb', 0.0):.0f}ᴍʙ</code> / <code>{snap.get('last_disk_total_mb', 0.0):.0f}ᴍʙ</code>, ᴀᴘᴘ ᴜsᴇᴅ : <code>{snap.get('last_app_storage_mb', 0.0):.1f}ᴍʙ</code>)\n"
        f"• <b>ᴄᴏɴᴛᴀɪɴᴇʀ ʀᴀᴍ :</b> <code>{snap['last_ram_pct']:.1f}%</code> (ғʀᴇᴇ : <code>{snap.get('last_free_mb', 0):.0f}ᴍʙ</code>, ᴘʀᴏᴄᴇss ʀss : <code>{snap.get('last_rss_mb', 0):.0f}ᴍʙ</code>)\n"
        f"• <b>ɪᴅʟᴇ ᴀᴜᴛᴏ-ᴜᴘᴅᴀᴛᴇ :</b> <code>{'ᴏɴ' if auto_upd else 'ᴏғғ'}</code> (<code>{snap['auto_updates']}</code> ᴀᴘᴘʟɪᴇᴅ)\n"
        f"• <b>ʏᴏᴜᴛᴜʙᴇ ғᴀʟʟʙᴀᴄᴋ sʜɪᴇʟᴅ :</b> {yt_shield} | <b>ʀᴇsᴄᴜᴇs :</b> <code>{rescues}</code> (<code>{src_summary}</code>)\n"
        f"• <b>ʜᴀɴᴅʟᴇᴅ ᴀsʏɴᴄ ᴇʀʀᴏʀs :</b> <code>{snap['unhandled_errors']}</code>\n"
        f"{err_line}\n"
        "💾 <b>ᴛᴇʟᴇɢʀᴀᴍ ᴛʀᴀᴄᴋ ᴄᴀᴄʜᴇ (sᴜʙ-1s ᴘʟᴀʏ)</b>\n"
        f"• <b>ᴄᴀᴄʜᴇᴅ ᴍᴏɴɢᴏ ᴛʀᴀᴄᴋs :</b> <code>{cached_total}</code>\n"
        f"• <b>ᴛᴇʟᴇɢʀᴀᴍ ᴄᴅɴ ʜɪᴛs :</b> <code>{cache_stats['tg_hits']}</code>\n"
        f"• <b>ʟᴏᴄᴀʟ ᴅɪsᴋ ʜɪᴛs :</b> <code>{cache_stats['disk_hits']}</code>\n"
        f"• <b>ʙᴀᴄᴋɢʀᴏᴜɴᴅ ᴜᴘʟᴏᴀᴅs :</b> <code>{cache_stats['uploads']}</code>\n\n"
        "<i>ᴛɪᴘ : ʀᴜɴ /selfheal now, /storage, ᴏʀ /cleanstorage now.</i>",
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
    aft_app = aft.get("app_storage") or {}
    if bkp.get("ok"):
        ledger_note = "" if bkp.get("ledger_saved", True) else " (⚠️ ᴍᴏɴɢᴏ ʟᴇᴅɢᴇʀ sᴋɪᴘᴘᴇᴅ)"
        bkp_line = (
            f"✅ ᴜᴘʟᴏᴀᴅᴇᴅ ᴛᴏ ɢʀᴏᴜᴘ (<code>{bkp.get('collections', 0)}</code> ᴅʙ ᴄᴏʟʟᴇᴄᴛɪᴏɴs, "
            f"<code>{off.get('uploaded', 0)}</code> ɴᴇᴡ / <code>{off.get('already_cached', 0)}</code> ᴀʟʀᴇᴀᴅʏ ɪɴ ᴛɢ+ᴍᴏɴɢᴏ)"
            f"{ledger_note}"
        )
    else:
        bkp_line = f"⚠️ ʙᴀᴄᴋᴜᴘ ᴡᴀʀɴɪɴɢ : <code>{html.escape(str(bkp.get('error') or 'sᴋɪᴘᴘᴇᴅ'))}</code>"
    return (
        "✅ <b>ʙᴀᴄᴋᴜᴘ &amp; sᴛᴏʀᴀɢᴇ ᴄʟᴇᴀɴᴜᴘ ᴄᴏᴍᴘʟᴇᴛᴇᴅ</b>\n\n"
        f"• <b>ɢʀᴏᴜᴘ + ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ :</b> {bkp_line}\n"
        f"• <b>ʟᴏᴄᴀʟ ғɪʟᴇs ᴄʟᴇᴀɴᴇᴅ :</b> <code>{cln.get('removed_files', 0)}</code> "
        f"(ᴀᴄᴛɪᴠᴇ ᴠᴄ ᴋᴇᴘᴛ : <code>{cln.get('skipped_protected', 0)}</code>)\n"
        f"• <b>ғʀᴇᴇᴅ sᴘᴀᴄᴇ :</b> <code>{res.get('freed_mb', 0.0):.2f}ᴍʙ</code> | "
        f"<b>ᴀᴘᴘ ɴᴏᴡ :</b> <code>{float(aft_app.get('total_mb', 0.0)):.2f}ᴍʙ</code> / <code>{float(aft.get('app_quota_mb', 2000.0)):.0f}ᴍʙ</code> "
        f"(<b>ʀᴀᴍ ᴄᴀᴄʜᴇs ᴛʀɪᴍᴍᴇᴅ :</b> <code>{res.get('trimmed_caches', 0)}</code>)\n"
        f"• <b>ᴏᴠᴇʀʟᴀʏ ᴅɪsᴋ :</b> <code>{float(bef.get('disk_pct', 0.0)):.1f}%</code> → "
        f"<code>{float(aft.get('disk_pct', 0.0)):.1f}%</code> "
        f"(<b>ᴜsᴇᴅ :</b> <code>{float(aft.get('disk_used_mb', 0.0)):.0f}ᴍʙ</code> · <b>ғʀᴇᴇ :</b> <code>{float(aft.get('disk_free_mb', 0.0)):.0f}ᴍʙ</code>)\n"
        f"• <b>ᴄᴏɴᴛᴀɪɴᴇʀ ʀᴀᴍ :</b> <code>{float(bef.get('ram_pct', 0.0)):.1f}%</code> → "
        f"<code>{float(aft.get('ram_pct', 0.0)):.1f}%</code> "
        f"(<b>ᴜsᴇᴅ :</b> <code>{float(aft.get('used_mb', 0.0)):.1f}ᴍʙ</code> · "
        f"<b>ғʀᴇᴇ :</b> <code>{float(aft.get('free_mb', 0.0)):.1f}ᴍʙ</code> / <code>{float(aft.get('total_mb', 512.0)):.0f}ᴍʙ</code>)"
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
            "💾 <b>sᴛᴇᴘ 1/3 : ʙᴀᴄᴋɪɴɢ ᴜᴘ ᴍᴏɴɢᴏᴅʙ &amp; ᴏғғʟᴏᴀᴅɪɴɢ ᴍᴇᴅɪᴀ ᴄᴀᴄʜᴇs ᴛᴏ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ...</b>\n"
            "<i>ʟᴏᴄᴀʟ sᴛᴏʀᴀɢᴇ ᴡɪʟʟ ʙᴇ ᴄʟᴇᴀɴᴇᴅ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ᴏɴᴄᴇ ʙᴀᴄᴋᴜᴘ ғɪɴɪsʜᴇs.</i>",
            parse_mode=ParseMode.HTML,
        )
        res = await backup_and_clean_storage(reason="manual_cmd", trigger_user_id=uid)
        return await wait.edit_text(
            _format_clean_done_html(res),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("🔄 ʀᴇғʀᴇsʜ sᴛᴀᴛᴜs", callback_data="sh_storage_stats"),
                        InlineKeyboardButton("❌ ᴄʟᴏsᴇ", callback_data="close"),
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
        return await callback.answer("🚫 ᴏɴʟʏ ᴏᴡɴᴇʀ ᴏʀ sᴜᴅᴏᴇʀs ᴄᴀɴ ʀᴜɴ sᴛᴏʀᴀɢᴇ ʙᴀᴄᴋᴜᴘ & ᴄʟᴇᴀɴᴜᴘ.", show_alert=True)
    with contextlib.suppress(Exception):
        await callback.answer("💾 ʙᴀᴄᴋɪɴɢ ᴜᴘ ᴛᴏ ɢʀᴏᴜᴘ & ᴄʟᴇᴀɴɪɴɢ sᴛᴏʀᴀɢᴇ...")
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            "💾 <b>sᴛᴇᴘ 1/3 : ʙᴀᴄᴋɪɴɢ ᴜᴘ ᴍᴏɴɢᴏᴅʙ &amp; ᴜᴘʟᴏᴀᴅɪɴɢ ᴜɴᴄᴀᴄʜᴇᴅ ᴍᴇᴅɪᴀ ᴛᴏ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ...</b>\n"
            "<i>ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ — ʟᴏᴄᴀʟ ᴋᴏʏᴇʙ sᴛᴏʀᴀɢᴇ ᴡɪʟʟ ʙᴇ ᴄʟᴇᴀɴᴇᴅ ʀɪɢʜᴛ ᴀғᴛᴇʀ ʙᴀᴄᴋᴜᴘ ᴄᴏᴍᴘʟᴇᴛᴇs.</i>",
            parse_mode=ParseMode.HTML,
        )
    res = await backup_and_clean_storage(reason="owner_button", trigger_user_id=uid)
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            _format_clean_done_html(res),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("🔄 ʀᴇғʀᴇsʜ sᴛᴀᴛᴜs", callback_data="sh_storage_stats"),
                        InlineKeyboardButton("❌ ᴄʟᴏsᴇ", callback_data="close"),
                    ]
                ]
            ),
        )


@app.on_callback_query(filters.regex(r"^sh_storage_stats$") & ~BANNED_USERS)
@capture_callback_err
async def cb_storage_stats(_, callback: CallbackQuery):
    uid = callback.from_user.id if callback.from_user else 0
    if not _is_owner_or_sudo(uid):
        return await callback.answer("🚫 ᴏɴʟʏ ᴏᴡɴᴇʀ ᴏʀ sᴜᴅᴏᴇʀs ᴄᴀɴ ɪɴsᴘᴇᴄᴛ ᴄᴏɴᴛᴀɪɴᴇʀ ᴛᴇʟᴇᴍᴇᴛʀʏ.", show_alert=True)
    with contextlib.suppress(Exception):
        await callback.answer("🔄 ʀᴇғʀᴇsʜᴇᴅ")
    txt = await format_storage_report()
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            txt,
            parse_mode=ParseMode.HTML,
            reply_markup=storage_alert_markup(),
        )


@app.on_callback_query(filters.regex(r"^sh_verify_backup$") & ~BANNED_USERS)
@capture_callback_err
async def cb_verify_backup(_, callback: CallbackQuery):
    uid = callback.from_user.id if callback.from_user else 0
    if not _is_owner_or_sudo(uid):
        return await callback.answer("🚫 ᴏɴʟʏ ᴏᴡɴᴇʀ ᴏʀ sᴜᴅᴏᴇʀs ᴄᴀɴ ᴠᴇʀɪғʏ ʙᴀᴄᴋᴜᴘs.", show_alert=True)
    with contextlib.suppress(Exception):
        await callback.answer("🧪 ᴠᴇʀɪғʏɪɴɢ ᴛɢ + ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ...")
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            "🧪 <b>ᴛᴇsᴛɪɴɢ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ + ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ &amp; ᴄᴀᴄʜᴇ...</b>\n"
            "<i>ᴄʜᴇᴄᴋɪɴɢ ᴅʙ sᴛᴀᴛs, ʟᴏɢ ɢʀᴏᴜᴘ ᴀᴄᴄᴇss &amp; ʟᴀᴛᴇsᴛ .ᴢɪᴘ ᴄʀᴄ ɪɴᴛᴇɢʀɪᴛʏ.</i>",
            parse_mode=ParseMode.HTML,
        )
    from AnnieXMedia.plugins.sudo.backup import verify_backup_and_cache_pipeline

    rep = await verify_backup_and_cache_pipeline(verify_archive=True)
    ms = rep.get("mongo_stats") or {}
    badge = "✅ <b>ᴀʟʟ ᴘᴀssᴇᴅ</b>" if rep["ok"] else "⚠️ <b>ɪssᴜᴇs ᴅᴇᴛᴇᴄᴛᴇᴅ</b>"
    err_block = (
        "\n• <b>ᴇʀʀᴏʀs :</b>\n  └ <code>" + "</code>\n  └ <code>".join(html.escape(e) for e in rep["errors"]) + "</code>"
        if rep["errors"]
        else "\n• <b>ᴇʀʀᴏʀs :</b> <code>ɴᴏɴᴇ — ᴛɢ + ᴍᴏɴɢᴏ ᴡᴏʀᴋɪɴɢ ᴘᴇʀғᴇᴄᴛʟʏ</code>"
    )
    txt = (
        f"🧪 <b>ᴛɢ + ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ &amp; ᴄᴀᴄʜᴇ ᴄʜᴇᴄᴋ</b> : {badge}\n\n"
        f"• <b>ᴍᴏɴɢᴏᴅʙ :</b> <code>{'✅ ᴏᴋ' if rep['mongo_ok'] else '❌ ғᴀɪʟᴇᴅ'}</code> "
        f"(ᴜsᴇᴅ <code>{ms.get('used_mb', 0.0):.2f}ᴍʙ</code> / ғʀᴇᴇ <code>{ms.get('free_mb', 0.0):.2f}ᴍʙ</code> / <code>{ms.get('quota_mb', 512.0):.0f}ᴍʙ</code>)\n"
        f"• <b>ᴛᴇʟᴇɢʀᴀᴍ ʟᴏɢ ɢʀᴏᴜᴘ :</b> <code>{'✅ ᴏᴋ' if rep['tg_group_ok'] else '❌ ᴇʀʀᴏʀ'}</code> "
        f"(<code>{html.escape(str(rep['tg_group_title'] or 'ɴ/ᴀ'))}</code>)\n"
        f"• <b>ʙᴀᴄᴋᴜᴘ .ᴢɪᴘ ɪɴᴛᴇɢʀɪᴛʏ :</b> <code>{'✅ ᴠᴇʀɪғɪᴇᴅ' if rep['archive_ok'] else '❌ ғᴀɪʟᴇᴅ'}</code> "
        f"(<code>{html.escape(str(rep['latest_zip'] or 'ɴᴏɴᴇ'))}</code>)\n"
        f"• <b>ᴠᴇʀɪғɪᴇᴅ ᴅᴀᴛᴀ :</b> <code>{rep['collections_verified']}</code> ᴄᴏʟʟᴇᴄᴛɪᴏɴs · "
        f"<code>{rep['docs_verified']}</code> ᴅᴏᴄs · <code>{rep['cached_tracks']}</code> ᴄᴀᴄʜᴇᴅ ᴛʀᴀᴄᴋs"
        f"{err_block}\n\n"
        "<i>ᴛɪᴘ : ʀᴜɴ /backup ᴛᴏ ᴜᴘʟᴏᴀᴅ ᴀ ғʀᴇsʜ ʙᴀᴄᴋᴜᴘ ᴏʀ /restore apply ᴛᴏ ʀᴇsᴛᴏʀᴇ ᴍᴏɴɢᴏᴅʙ.</i>"
    )
    with contextlib.suppress(Exception):
        await callback.edit_message_text(
            txt,
            parse_mode=ParseMode.HTML,
            reply_markup=storage_alert_markup(),
        )


def _autoupdate_markup(cur: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⚡ ᴇɴᴀʙʟᴇ", callback_data="aupd|1"),
                InlineKeyboardButton("⛔ ᴅɪꜱᴀʙʟᴇᴅ" if not cur else "⏸ ᴅɪꜱᴀʙʟᴇ", callback_data="aupd|0"),
            ],
            [
                InlineKeyboardButton("🔍 ᴄʜᴇᴄᴋ ɴᴏᴡ", callback_data="aupd|now"),
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close"),
            ],
        ]
    )


def _autoupdate_text(cur: bool) -> str:
    lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
    return (
        f"🔄 <b>ɪᴅʟᴇ ᴀᴜᴛᴏ-ᴜᴘᴅᴀᴛᴇ :</b> <code>{lbl}</code>\n\n"
        "<i>ᴡʜᴇɴ ᴢᴇʀᴏ ᴠᴏɪᴄᴇ ᴄʜᴀᴛꜱ ᴀʀᴇ ᴀᴄᴛɪᴠᴇ, ᴛʜᴇ ʙᴏᴛ ᴘᴜʟʟꜱ ᴜᴘꜱᴛʀᴇᴀᴍ ᴜᴘᴅᴀᴛᴇꜱ &amp; ʀᴇꜱᴛᴀʀᴛꜱ ᴄʟᴇᴀɴʟʏ.</i>\n"
        "• <b>ᴜꜱᴀɢᴇ :</b> <code>/autoupdate on</code> | <code>off</code> | <code>now</code>"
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
    elif arg in ("off", "disable", "0", "no"):
        await autoupdate_off()
    elif arg in ("now", "run", "check"):
        wait = await message.reply_text("🔍 ᴄʜᴇᴄᴋɪɴɢ ᴜᴘꜱᴛʀᴇᴀᴍ ʀᴇᴘᴏꜱɪᴛᴏʀʏ ꜰᴏʀ ᴜᴘᴅᴀᴛᴇꜱ...")
        status = await check_and_run_auto_update_now()
        return await wait.edit_text(html.escape(str(status)), parse_mode=ParseMode.HTML)

    current = await is_autoupdate()
    return await message.reply_text(
        _autoupdate_text(current),
        parse_mode=ParseMode.HTML,
        reply_markup=_autoupdate_markup(current),
    )


@app.on_callback_query(filters.regex(r"^aupd\|(0|1|now)$") & SUDOERS & ~BANNED_USERS)
@capture_callback_err
async def cb_autoupdate_toggle(_, cb: CallbackQuery):
    act = cb.data.split("|", 1)[1]
    if act == "now":
        await cb.answer("🔍 ᴄʜᴇᴄᴋɪɴɢ ᴜᴘꜱᴛʀᴇᴀᴍ...", show_alert=False)
        status = await check_and_run_auto_update_now()
        with contextlib.suppress(Exception):
            await cb.edit_message_text(
                html.escape(str(status)),
                parse_mode=ParseMode.HTML,
                reply_markup=_autoupdate_markup(await is_autoupdate()),
            )
        return
    if act == "1":
        await autoupdate_on()
    else:
        await autoupdate_off()
    cur = await is_autoupdate()
    await cb.answer(f"ᴀᴜᴛᴏ-ᴜᴘᴅᴀᴛᴇ: {'ᴏɴ' if cur else 'ᴏꜰꜰ'}")
    with contextlib.suppress(Exception):
        await cb.edit_message_text(
            _autoupdate_text(cur),
            parse_mode=ParseMode.HTML,
            reply_markup=_autoupdate_markup(cur),
        )
