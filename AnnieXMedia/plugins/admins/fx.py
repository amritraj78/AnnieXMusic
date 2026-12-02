# Authored By Certified Coders © 2025
"""Pro Audio Studio DSP Effects (/bass, /8d, /slowed, /nightcore, /normal), /volume, /sleeptimer & /247."""
from pyrogram import filters
from pyrogram.enums import ChatMemberStatus
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.call import AUDIO_FX_FILTERS, StreamController, get_audio_settings
from AnnieXMedia.core.vc_state import get_sleep_remaining, set_sleep_timer
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils import AdminRightsCheck
from AnnieXMedia.utils.database import (
    disable_247,
    enable_247,
    is_247,
    is_active_chat,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.inline import close_markup
from config import BANNED_USERS

_FX_LABELS = {
    "normal": "🎵 Normal (Studio Flat)",
    "bass": "🔊 Deep Bass Boost",
    "8d": "🎧 8D Spatial Surround",
    "lofi": "🎸 Lofi Warm Vinyl",
    "vocal": "🎤 Crystal Vocal Boost",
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
            "slowed",
            "nightcore",
            "normal",
            "resetfx",
            "cbass",
            "c8d",
            "clofi",
            "cvocal",
            "cslowed",
            "cnightcore",
            "cnormal",
        ]
    )
    & filters.group
    & ~BANNED_USERS
)
@AdminRightsCheck
async def cmd_audio_fx(_, message: Message, _lang, chat_id: int):
    """Apply real-time FFmpeg DSP audio filter presets on the active Voice Chat."""
    cmd = (message.command[0] if message.command else "normal").lower()
    if cmd.startswith("c") and cmd[1:] in AUDIO_FX_FILTERS:
        cmd = cmd[1:]
    preset = "normal" if cmd == "resetfx" else cmd
    if preset not in AUDIO_FX_FILTERS:
        preset = "normal"

    if not await is_active_chat(chat_id):
        return await message.reply_text(_lang["general_5"], reply_markup=close_markup(_lang))

    status = await message.reply_text(f"🎛️ Applying **{_FX_LABELS.get(preset, preset)}**…")
    try:
        res = await StreamController.apply_audio_settings(chat_id, fx=preset)
        who = message.from_user.mention if message.from_user else "Admin"
        await status.edit_text(
            f"✨ **Audio Filter Updated**\n"
            f"• **Preset:** `{_FX_LABELS.get(str(res['fx']), res['fx'])}`\n"
            f"• **Volume:** `{res['volume']}%`\n"
            f"• **By:** {who}",
            reply_markup=close_markup(_lang),
        )
    except Exception as exc:
        await status.edit_text(f"❌ Could not apply audio effect: `{type(exc).__name__}`")


@app.on_message(
    filters.command(["volume", "vol", "cvolume", "cvol"])
    & filters.group
    & ~BANNED_USERS
)
@AdminRightsCheck
async def cmd_volume(_, message: Message, _lang, chat_id: int):
    """Adjust Voice Chat output volume (`10` to `200`%)."""
    cur = get_audio_settings(chat_id)
    if len(message.command or []) < 2:
        return await message.reply_text(
            f"🔊 **Current Volume:** `{cur['volume']}%`\n"
            "Usage: `/volume 10-200` (example: `/volume 130`)",
            reply_markup=close_markup(_lang),
        )

    raw = message.command[1].strip().rstrip("%")
    try:
        vol = int(raw)
    except ValueError:
        return await message.reply_text("❌ Enter a valid number between `10` and `200`.")

    if not (10 <= vol <= 200):
        return await message.reply_text("⚠️ Volume must be between `10` and `200`%.")

    if not await is_active_chat(chat_id):
        return await message.reply_text(_lang["general_5"], reply_markup=close_markup(_lang))

    try:
        res = await StreamController.apply_audio_settings(chat_id, volume=vol)
        who = message.from_user.mention if message.from_user else "Admin"
        await message.reply_text(
            f"🔊 **Volume set to `{res['volume']}%`** (by {who})",
            reply_markup=close_markup(_lang),
        )
    except Exception as exc:
        await message.reply_text(f"❌ Volume update failed: `{type(exc).__name__}`")


@app.on_message(
    filters.command(["sleeptimer", "stimer", "autostop"])
    & filters.group
    & ~BANNED_USERS
)
@AdminRightsCheck
async def cmd_sleeptimer(_, message: Message, _lang, chat_id: int):
    """Set or cancel an automatic Voice Chat shutdown timer (`1` to `360` minutes)."""
    if len(message.command or []) < 2:
        rem = get_sleep_remaining(chat_id)
        if rem > 0:
            mins, secs = divmod(rem, 60)
            return await message.reply_text(
                f"🌙 **Sleep Timer Active:** `{mins}m {secs}s` remaining.\n"
                "Use `/sleeptimer off` to cancel or `/sleeptimer 30` to reset.",
                reply_markup=close_markup(_lang),
            )
        return await message.reply_text(
            "🌙 **Sleep Timer**\nUsage: `/sleeptimer <minutes>` (1–360) or `/sleeptimer off`.",
            reply_markup=close_markup(_lang),
        )

    arg = message.command[1].strip().lower()
    if arg in ("off", "cancel", "stop", "0"):
        set_sleep_timer(chat_id, 0)
        return await message.reply_text("✅ **Sleep Timer Cancelled.**", reply_markup=close_markup(_lang))

    try:
        mins = int(arg)
    except ValueError:
        return await message.reply_text("❌ Enter minutes (e.g. `/sleeptimer 30`) or `off`.")

    if not (1 <= mins <= 360):
        return await message.reply_text("⚠️ Sleep timer must be between `1` and `360` minutes.")

    if not await is_active_chat(chat_id):
        return await message.reply_text(_lang["general_5"], reply_markup=close_markup(_lang))

    set_sleep_timer(chat_id, mins)
    await message.reply_text(
        f"🌙 **Sleep Timer Set:** Voice Chat will stop automatically in **{mins} minute(s)**.",
        reply_markup=close_markup(_lang),
    )


@app.on_message(filters.command(["247", "c247"]) & filters.group & ~BANNED_USERS)
@language
async def cmd_247(_, message: Message, _lang):
    """Toggle 24/7 Mode so the assistant never auto-leaves idle Voice Chats."""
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
    cur = await is_247(message.chat.id)
    if arg in ("on", "enable", "1", "yes"):
        new_state = True
    elif arg in ("off", "disable", "0", "no"):
        new_state = False
    else:
        new_state = not cur

    if new_state:
        await enable_247(message.chat.id)
    else:
        await disable_247(message.chat.id)

    lbl = "✅ **Enabled**" if new_state else "⛔ **Disabled**"
    await message.reply_text(
        f"♾️ **24/7 Mode:** {lbl}\n\n"
        f"{'Assistant will stay in this group even when Voice Chat is quiet.' if new_state else 'Standard auto-leave/auto-end rules restored.'}",
        reply_markup=close_markup(_lang),
    )
