# Authored By Certified Coders © 2025
"""Pro Audio Studio DSP Effects (/bass, /8d, /slowed, /nightcore, /normal), /volume, /sleeptimer & /247."""
import html
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import AUDIO_FX_FILTERS, StreamController, get_audio_settings
from AnnieXMedia.core.vc_state import get_sleep_remaining, set_sleep_timer
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils import AdminRightsCheck
from AnnieXMedia.utils.database import (
    disable_247,
    enable_247,
    get_cmode,
    is_247,
    is_active_chat,
    is_autoadmin_sync,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.exceptions import AssistantErr
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS

_FX_LABELS = {
    "normal": "🎵 Normal (Studio Flat)",
    "bass": "🔊 Deep Bass Boost",
    "8d": "🎧 8D Spatial Surround",
    "lofi": "🎸 Lofi Warm Vinyl",
    "vocal": "🎤 Crystal Vocal Boost",
    "karaoke": "🎙️ Karaoke (Instrumental)",
    "concert": "🏟️ Concert Hall 3D",
    "chipmunk": "🐿️ Chipmunk Pitch",
    "vaporwave": "🌆 Vaporwave Chill",
    "slowed": "🌙 Slowed + Reverb",
    "nightcore": "⚡ Nightcore Energy",
}


@app.on_message(
    filters.command(
        [
            "bass",
            "8d",
            "lofi",
            "vocal",
            "karaoke",
            "vocaloff",
            "concert",
            "chipmunk",
            "vaporwave",
            "slowed",
            "nightcore",
            "normal",
            "resetfx",
            "cbass",
            "c8d",
            "clofi",
            "cvocal",
            "ckaraoke",
            "cconcert",
            "cchipmunk",
            "cvaporwave",
            "cslowed",
            "cnightcore",
            "cnormal",
        ]
    )
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@AdminRightsCheck
async def cmd_audio_fx(_, message: Message, _lang, chat_id: int):
    """Apply real-time FFmpeg DSP audio filter presets on the active Voice Chat."""
    cmd = (message.command[0] if message.command else "normal").lower()
    if cmd.startswith("c") and cmd != "concert" and cmd != "chipmunk" and cmd[1:] in AUDIO_FX_FILTERS:
        cmd = cmd[1:]
    if cmd == "vocaloff":
        preset = "karaoke"
    elif cmd == "resetfx":
        preset = "normal"
    else:
        preset = cmd
    if preset not in AUDIO_FX_FILTERS:
        preset = "normal"

    if not await is_active_chat(chat_id):
        return await message.reply_text(_lang["general_5"], reply_markup=close_markup(_lang))

    status = await message.reply_text(
        f"🎛️ Applying <b>{html.escape(_FX_LABELS.get(preset, preset))}</b>…",
        parse_mode=ParseMode.HTML,
    )
    try:
        res = await StreamController.apply_audio_settings(chat_id, fx=preset)
        who = message.from_user.mention if message.from_user else "Admin"
        await status.edit_text(
            f"✨ <b>Audio Filter Updated</b>\n"
            f"• <b>Preset:</b> <code>{html.escape(str(_FX_LABELS.get(str(res['fx']), res['fx'])))}</code>\n"
            f"• <b>Volume:</b> <code>{res['volume']}%</code>\n"
            f"• <b>By:</b> {who}",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )
    except AssistantErr as exc:
        await status.edit_text(
            f"⚠️ <code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        await status.edit_text(
            f"❌ Could not apply audio effect: <code>{type(exc).__name__}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(
    filters.command(["volume", "vol", "cvolume", "cvol"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@AdminRightsCheck
async def cmd_volume(_, message: Message, _lang, chat_id: int):
    """Adjust Voice Chat output volume (`10` to `200`%)."""
    cur = get_audio_settings(chat_id)
    if len(message.command or []) < 2:
        return await message.reply_text(
            f"🔊 <b>Current Volume:</b> <code>{cur['volume']}%</code>\n"
            "Usage: <code>/volume 10-200</code> (example: <code>/volume 130</code>)",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )

    raw = message.command[1].strip().rstrip("%")
    try:
        vol = int(raw)
    except ValueError:
        return await message.reply_text(
            "❌ Enter a valid number between <code>10</code> and <code>200</code>.",
            parse_mode=ParseMode.HTML,
        )

    if not (10 <= vol <= 200):
        return await message.reply_text(
            "⚠️ Volume must be between <code>10</code> and <code>200</code>%.",
            parse_mode=ParseMode.HTML,
        )

    if not await is_active_chat(chat_id):
        return await message.reply_text(_lang["general_5"], reply_markup=close_markup(_lang))

    try:
        res = await StreamController.apply_audio_settings(chat_id, volume=vol)
        who = message.from_user.mention if message.from_user else "Admin"
        await message.reply_text(
            f"🔊 <b>Volume set to <code>{res['volume']}%</code></b> (by {who})",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )
    except AssistantErr as exc:
        await message.reply_text(
            f"⚠️ <code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        await message.reply_text(
            f"❌ Volume update failed: <code>{type(exc).__name__}</code>",
            parse_mode=ParseMode.HTML,
        )


@app.on_message(
    filters.command(["sleeptimer", "stimer", "autostop", "csleeptimer", "cstimer", "cautostop"])
    & filters.group
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@AdminRightsCheck
async def cmd_sleeptimer(_, message: Message, _lang, chat_id: int):
    """Set or cancel an automatic Voice Chat shutdown timer (`1` to `360` minutes)."""
    if len(message.command or []) < 2:
        rem = get_sleep_remaining(chat_id)
        if rem > 0:
            mins, secs = divmod(rem, 60)
            return await message.reply_text(
                f"🌙 <b>Sleep Timer Active:</b> <code>{mins}m {secs}s</code> remaining.\n"
                "Use <code>/sleeptimer off</code> to cancel or <code>/sleeptimer 30</code> to reset.",
                parse_mode=ParseMode.HTML,
                reply_markup=close_markup(_lang),
            )
        return await message.reply_text(
            "🌙 <b>Sleep Timer</b>\nUsage: <code>/sleeptimer &lt;minutes&gt;</code> (1–360) or <code>/sleeptimer off</code>.",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )

    arg = message.command[1].strip().lower()
    if arg in ("off", "cancel", "stop", "0"):
        set_sleep_timer(chat_id, 0)
        return await message.reply_text(
            "✅ <b>Sleep Timer Cancelled.</b>",
            parse_mode=ParseMode.HTML,
            reply_markup=close_markup(_lang),
        )

    try:
        mins = int(arg)
    except ValueError:
        return await message.reply_text(
            "❌ Enter minutes (e.g. <code>/sleeptimer 30</code>) or <code>off</code>.",
            parse_mode=ParseMode.HTML,
        )

    if not (1 <= mins <= 360):
        return await message.reply_text(
            "⚠️ Sleep timer must be between <code>1</code> and <code>360</code> minutes.",
            parse_mode=ParseMode.HTML,
        )

    if not await is_active_chat(chat_id):
        return await message.reply_text(_lang["general_5"], reply_markup=close_markup(_lang))

    set_sleep_timer(chat_id, mins)
    await message.reply_text(
        f"🌙 <b>Sleep Timer Set:</b> Voice Chat will stop automatically in <b>{mins} minute(s)</b>.",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )


@app.on_message(filters.command(["247", "c247"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_247(_, message: Message, _lang):
    """Toggle 24/7 Mode so the assistant never auto-leaves idle Voice Chats."""
    uid = message.from_user.id if message.from_user else 0
    is_anon_admin = bool(message.sender_chat and message.chat and message.sender_chat.id == message.chat.id and await is_autoadmin_sync())
    if not uid and not is_anon_admin:
        return await message.reply_text(_lang["general_3"])

    if not is_anon_admin and uid not in SUDOERS:
        try:
            member = await app.get_chat_member(message.chat.id, uid)
            if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                return await message.reply_text(_lang["admin_14"], reply_markup=close_markup(_lang))
        except Exception:
            return await message.reply_text(_lang["admin_14"], reply_markup=close_markup(_lang))

    cmd_name = (message.command[0] if message.command else "247").lower()
    target_chat = message.chat.id
    if cmd_name.startswith("c"):
        cmode_chat = await get_cmode(message.chat.id)
        if cmode_chat is None:
            return await message.reply_text(_lang["setting_7"], reply_markup=close_markup(_lang))
        target_chat = cmode_chat

    arg = message.command[1].lower() if len(message.command or []) > 1 else ""
    cur = await is_247(target_chat)
    if arg in ("on", "enable", "1", "yes"):
        new_state = True
    elif arg in ("off", "disable", "0", "no"):
        new_state = False
    else:
        new_state = not cur

    if new_state:
        await enable_247(target_chat)
    else:
        await disable_247(target_chat)

    lbl = "✅ <b>Enabled</b>" if new_state else "⛔ <b>Disabled</b>"
    await message.reply_text(
        f"♾️ <b>24/7 Mode:</b> {lbl}\n\n"
        f"{'Assistant will stay in this group even when Voice Chat is quiet.' if new_state else 'Standard auto-leave/auto-end rules restored.'}",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )
