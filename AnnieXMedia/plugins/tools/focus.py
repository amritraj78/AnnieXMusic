# Authored By Certified Coders © 2025
"""Focus & Party Social Tools: /ambient, /pomodoro, /npcard, /quests, /partytime, /partylink."""
import asyncio
import contextlib
import html
import os
import re
import time
from typing import Dict

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import Message

from AnnieXMedia import YouTube, app
from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat
from AnnieXMedia.core.charts import get_arcade_profile
from AnnieXMedia.core.party_sync import (
    get_party_status,
    get_user_quests,
    link_party,
    rare_title_for_xp,
    scheduled_partiesdb,
    synth_dj_voice,
    unlink_party,
)
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.core.webapp_api import enqueue_track_batch
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import get_cmode, get_playtype
from AnnieXMedia.utils.decorators import AdminRightsCheck
from AnnieXMedia.utils.decorators.admins import _ensure_adminlist
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.inline import close_markup
from AnnieXMedia.utils.thumbnails import generate_story_card
import config
from config import BANNED_USERS

_AMBIENT_PRESETS = {
    "rain": ("🌧️ ʀᴀɪɴ & ᴛʜᴜɴᴅᴇʀ", "Gentle Rain Sounds for Sleep and Study"),
    "cafe": ("☕ ᴄᴏᴢʏ ᴄᴀғᴇ", "Coffee Shop Jazz Ambience Instrumental"),
    "fireplace": ("🔥 ғɪʀᴇᴘʟᴀᴄᴇ", "Crackling Fireplace Cozy Warmth Ambience"),
    "ocean": ("🌊 ᴏᴄᴇᴀɴ ᴡᴀᴠᴇs", "Calm Ocean Waves Relaxing Ambience"),
    "lofi": ("📚 sᴛᴜᴅʏ ʟᴏ-ғɪ", "Lofi Hip Hop Beats to Relax Study"),
}
_ACTIVE_POMODORO: Dict[int, asyncio.Task] = {}


async def _pomodoro_loop(chat_id: int, work_min: int, break_min: int, by_mention: str) -> None:
    try:
        for cycle in range(1, 5):
            await asyncio.sleep(work_min * 60)
            clip = await synth_dj_voice(
                f"Focus cycle {cycle} complete! Take a {break_min} minute break and stretch."
            )
            cap = f"🍅 <b>ᴘᴏᴍᴏᴅᴏʀᴏ ᴄʏᴄʟᴇ {cycle} ᴄᴏᴍᴘʟᴇᴛᴇ!</b> ({by_mention})\n• <i>ᴛᴀᴋᴇ ᴀ <code>{break_min}m</code> ʙʀᴇᴀᴋ!</i>"
            if clip and os.path.isfile(clip):
                with contextlib.suppress(Exception):
                    await app.send_voice(chat_id, voice=clip, caption=cap, parse_mode=ParseMode.HTML)
            else:
                with contextlib.suppress(Exception):
                    await app.send_message(chat_id, cap, parse_mode=ParseMode.HTML)

            await asyncio.sleep(break_min * 60)
            clip2 = await synth_dj_voice(f"Break over! Starting focus cycle {cycle + 1} for {work_min} minutes.")
            cap2 = f"📚 <b>ʙʀᴇᴀᴋ ᴏᴠᴇʀ — ᴄʏᴄʟᴇ {cycle + 1} sᴛᴀʀᴛɪɴɢ!</b> (<code>{work_min}m</code> ғᴏᴄᴜs)"
            if clip2 and os.path.isfile(clip2):
                with contextlib.suppress(Exception):
                    await app.send_voice(chat_id, voice=clip2, caption=cap2, parse_mode=ParseMode.HTML)
            else:
                with contextlib.suppress(Exception):
                    await app.send_message(chat_id, cap2, parse_mode=ParseMode.HTML)
    except asyncio.CancelledError:
        pass
    finally:
        cur = _ACTIVE_POMODORO.get(chat_id)
        if cur is asyncio.current_task():
            _ACTIVE_POMODORO.pop(chat_id, None)


@app.on_message(filters.command(["ambient", "focusmusic"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_ambient(_, message: Message, _lang):
    """Play ambient study/focus soundscapes in VC (`/ambient rain|cafe|fireplace|ocean|lofi`)."""
    chat_id = message.chat.id
    uid = message.from_user.id if message.from_user else 0
    if await get_playtype(chat_id) != "Everyone" and uid not in SUDOERS:
        if uid not in await _ensure_adminlist(chat_id):
            return await message.reply_text(_lang["play_4"])

    arg = message.command[1].strip().lower() if len(message.command or []) > 1 else ""
    if arg not in _AMBIENT_PRESETS:
        keys_str = " · ".join(f"<code>{k}</code>" for k in _AMBIENT_PRESETS)
        return await message.reply_text(
            f"🌿 <b>ᴀᴍʙɪᴇɴᴛ ғᴏᴄᴜs sᴏᴜɴᴅs</b>\n\n• <b>ᴜsᴀɢᴇ :</b> <code>/ambient &lt;mode&gt;</code>\n• <b>ᴍᴏᴅᴇs :</b> {keys_str}",
            parse_mode=ParseMode.HTML,
        )

    label, query = _AMBIENT_PRESETS[arg]
    status = await message.reply_text(f"🌿 <b>sᴛᴀʀᴛɪɴɢ {label}...</b>", parse_mode=ParseMode.HTML)
    details, vid = await YouTube.track(query)
    vc_cid = await get_cmode(chat_id) or chat_id
    ok_ass, err_ass = await ensure_assistant_in_chat(vc_cid)
    if not ok_ass:
        return await status.edit_text(f"❌ <code>{html.escape(err_ass or 'Assistant unavailable')}</code>", parse_mode=ParseMode.HTML)
    cnt, err = await enqueue_track_batch(
        vc_cid,
        uid,
        message.from_user.mention if message.from_user else "Listener",
        [{"vidid": vid, "title": details.get("title") or label, "duration": details.get("duration_min") or "10:00"}],
        max_count=1,
        original_chat_id=chat_id,
    )
    if cnt:
        await status.edit_text(f"🌿 <b>{label} ᴀᴄᴛɪᴠᴇ ɪɴ ᴠᴏɪᴄᴇ ᴄʜᴀᴛ!</b>", parse_mode=ParseMode.HTML, reply_markup=close_markup(_lang))
    else:
        await status.edit_text(f"❌ <code>{html.escape(err or 'Failed')}</code>", parse_mode=ParseMode.HTML)


@app.on_message(filters.command(["pomodoro", "study"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_pomodoro(_, message: Message, _lang):
    """Start or stop a group Pomodoro focus timer with voice break reminders."""
    chat_id = message.chat.id
    args = [a.strip().lower() for a in (message.command or [])[1:] if a.strip()]
    if args and args[0] in ("stop", "off", "cancel"):
        t = _ACTIVE_POMODORO.pop(chat_id, None)
        if t and not t.done():
            t.cancel()
            return await message.reply_text("🛑 <b>ᴘᴏᴍᴏᴅᴏʀᴏ ᴛɪᴍᴇʀ sᴛᴏᴘᴘᴇᴅ.</b>", parse_mode=ParseMode.HTML)
        return await message.reply_text("ℹ️ <b>ɴᴏ ᴀᴄᴛɪᴠᴇ ᴘᴏᴍᴏᴅᴏʀᴏ ɪɴ ᴛʜɪs ɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)

    if chat_id in _ACTIVE_POMODORO and not _ACTIVE_POMODORO[chat_id].done():
        return await message.reply_text("🍅 <b>ᴘᴏᴍᴏᴅᴏʀᴏ ᴀʟʀᴇᴀᴅʏ ʀᴜɴɴɪɴɢ!</b> ᴜsᴇ <code>/pomodoro stop</code> ᴛᴏ ᴇɴᴅ.", parse_mode=ParseMode.HTML)

    work_m = max(5, min(60, int(args[0]))) if (len(args) >= 1 and args[0].isdigit()) else 25
    break_m = max(1, min(30, int(args[1]))) if (len(args) >= 2 and args[1].isdigit()) else 5
    by_m = message.from_user.mention if message.from_user else "Group"
    _ACTIVE_POMODORO[chat_id] = spawn_task(
        _pomodoro_loop(chat_id, work_m, break_m, by_m), name=f"pomo_{chat_id}"
    )
    await message.reply_text(
        f"🍅 <b>ᴘᴏᴍᴏᴅᴏʀᴏ sᴛᴜᴅʏ sᴇssɪᴏɴ sᴛᴀʀᴛᴇᴅ!</b>\n\n"
        f"• <b>ғᴏᴄᴜs :</b> <code>{work_m} ᴍɪɴ</code> · <b>ʙʀᴇᴀᴋ :</b> <code>{break_m} ᴍɪɴ</code>\n"
        "• <i>ᴛɪᴘ: ᴘᴀɪʀ ᴡɪᴛʜ <code>/ambient lofi</code>!</i>",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )


@app.on_message(filters.command(["npcard", "storycard"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_npcard(_, message: Message, _lang):
    """Generate a 9:16 Velvet Aurora Story Card with QR link for the current VC track."""
    vc_cid = await get_cmode(message.chat.id) or message.chat.id
    q = db.get(vc_cid) or []
    if not q or not isinstance(q[0], dict):
        return await message.reply_text(_lang["queue_2"])
    track = q[0]
    status = await message.reply_text("🎨 <b>ʀᴇɴᴅᴇʀɪɴɢ 9:16 ᴠɪɴʏʟ sᴛᴏʀʏ ᴄᴀʀᴅ...</b>", parse_mode=ParseMode.HTML)
    bot_u = (getattr(app, "username", None) or getattr(config, "BOT_USERNAME", "") or "").lstrip("@")
    deep_link = f"https://t.me/{bot_u}?start=info_{track.get('vidid') or 'webapp'}" if bot_u else ""
    card = await generate_story_card(track, message.chat.title or "Voice Chat", deep_link)
    if not card or not await asyncio.to_thread(os.path.isfile, card):
        with contextlib.suppress(Exception):
            await status.edit_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ɢᴇɴᴇʀᴀᴛᴇ sᴛᴏʀʏ ᴄᴀʀᴅ.</b>", parse_mode=ParseMode.HTML)
        return
    try:
        with contextlib.suppress(Exception):
            await message.reply_photo(
                photo=card,
                caption=f"💿 <b>ɴᴏᴡ ᴘʟᴀʏɪɴɢ ɪɴ {html.escape(message.chat.title or 'ɢʀᴏᴜᴘ')}</b>\n<code>{html.escape(str(track.get('title') or '')[:60])}</code>",
                parse_mode=ParseMode.HTML,
                reply_markup=close_markup(_lang),
            )
        with contextlib.suppress(Exception):
            await status.delete()
    finally:
        with contextlib.suppress(OSError):
            await asyncio.to_thread(os.remove, card)


@app.on_message(filters.command(["quests", "dailyquests"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def cmd_quests(_, message: Message, _lang):
    """View daily music & arcade quests + rare rank badge."""
    if not message.from_user:
        return
    uid = message.from_user.id
    q_data, prof = await asyncio.gather(
        get_user_quests(uid),
        get_arcade_profile(uid),
    )
    xp = int((prof or {}).get("xp") or 0)
    lv = int((prof or {}).get("level") or 1)
    title_badge = rare_title_for_xp(xp)
    rows = []
    for it in q_data["items"]:
        mark = "✅" if it["done"] else "⏳"
        rows.append(
            f"{mark} <b>{it['label']}</b> — <code>{it['progress']}/{it['target']}</code> (<code>+{it['xp']} xᴘ</code>)"
        )
    await message.reply_text(
        f"🏅 <b>ᴅᴀɪʟʏ ǫᴜᴇsᴛs &amp; ᴛɪᴛʟᴇ</b> ({q_data['day']})\n\n"
        f"• <b>ʀᴀɴᴋ :</b> {title_badge} · ʟᴠ <code>{lv}</code> (<code>{xp} xᴘ</code>)\n\n"
        + "\n".join(rows),
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_lang),
    )


@app.on_message(filters.command(["partytime", "parties", "cancelparty"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminRightsCheck
async def cmd_partytime(cli, message: Message, _, chat_id: int):
    """Schedule a group listening party (`/partytime +15m Kesariya`)."""
    orig_cid = message.chat.id
    cmd = message.command[0].lower()
    raw = (message.text or "").split(None, 1)
    arg = raw[1].strip() if len(raw) > 1 else ""

    if cmd == "parties" or not arg or arg.lower() == "list":
        docs = await scheduled_partiesdb.find({"chat_id": orig_cid}).sort("trigger_at", 1).to_list(length=5)
        if not docs:
            return await message.reply_text(
                "🎉 <b>ɴᴏ sᴄʜᴇᴅᴜʟᴇᴅ ᴘᴀʀᴛɪᴇs.</b>\n• <b>ᴜsᴀɢᴇ :</b> <code>/partytime +15m &lt;song&gt;</code>",
                parse_mode=ParseMode.HTML,
            )
        lines = []
        for idx, d in enumerate(docs, 1):
            mins_left = max(1, (int(d["trigger_at"]) - int(time.time())) // 60)
            lines.append(f"<code>{idx}.</code> <code>{html.escape(d['query'][:36])}</code> — ɪɴ <code>{mins_left}m</code>")
        return await message.reply_text(
            "🎉 <b>sᴄʜᴇᴅᴜʟᴇᴅ ʟɪsᴛᴇɴɪɴɢ ᴘᴀʀᴛɪᴇs</b>\n\n" + "\n".join(lines) + "\n\n<i>ᴜsᴇ /cancelparty &lt;num&gt; ᴛᴏ ᴄᴀɴᴄᴇʟ.</i>",
            parse_mode=ParseMode.HTML,
        )

    if cmd == "cancelparty":
        if not arg.isdigit():
            return await message.reply_text("❌ ᴜsᴇ <code>/cancelparty 1</code>.", parse_mode=ParseMode.HTML)
        docs = await scheduled_partiesdb.find({"chat_id": orig_cid}).sort("trigger_at", 1).to_list(length=5)
        idx = int(arg) - 1
        if idx < 0 or idx >= len(docs):
            return await message.reply_text("❌ <b>ᴘᴀʀᴛʏ ɪɴᴅᴇx ɴᴏᴛ ғᴏᴜɴᴅ.</b>", parse_mode=ParseMode.HTML)
        await scheduled_partiesdb.delete_one({"_id": docs[idx]["_id"]})
        return await message.reply_text("🗑️ <b>sᴄʜᴇᴅᴜʟᴇᴅ ᴘᴀʀᴛʏ ᴄᴀɴᴄᴇʟʟᴇᴅ.</b>", parse_mode=ParseMode.HTML)

    parts = arg.split(None, 1)
    if len(parts) < 2:
        return await message.reply_text("🎉 <b>ᴜsᴀɢᴇ :</b> <code>/partytime +15m Tum Hi Ho</code>", parse_mode=ParseMode.HTML)
    t_str, song_q = parts[0].strip().lower(), parts[1].strip()[:120]
    m = re.match(r"^\+?(\d{1,3})m$", t_str)
    if m:
        delay_min = max(1, min(720, int(m.group(1))))
        trigger_ts = int(time.time()) + delay_min * 60
    else:
        return await message.reply_text("❌ <b>ᴛɪᴍᴇ ғᴏʀᴍᴀᴛ :</b> ᴜsᴇ <code>+15m</code> ᴏʀ <code>15m</code> (<code>1..720m</code>).", parse_mode=ParseMode.HTML)

    cur_cnt = await scheduled_partiesdb.count_documents({"chat_id": orig_cid})
    if cur_cnt >= 5:
        return await message.reply_text("⚠️ <b>ᴍᴀx 5 sᴄʜᴇᴅᴜʟᴇᴅ ᴘᴀʀᴛɪᴇs ᴘᴇʀ ɢʀᴏᴜᴘ.</b>", parse_mode=ParseMode.HTML)
    by_name = (message.from_user.first_name if message.from_user else None) or "Host"
    await scheduled_partiesdb.insert_one(
        {"chat_id": orig_cid, "trigger_at": trigger_ts, "query": song_q, "creator_name": by_name}
    )
    await message.reply_text(
        f"🎉 <b>ᴘᴀʀᴛʏ sᴄʜᴇᴅᴜʟᴇᴅ!</b>\n• <b>sᴛᴀʀᴛs ɪɴ :</b> <code>{delay_min} ᴍɪɴ</code>\n• <b>ᴛʀᴀᴄᴋ :</b> <code>{html.escape(song_q)}</code>",
        parse_mode=ParseMode.HTML,
        reply_markup=close_markup(_),
    )


@app.on_message(filters.command(["partylink", "unpartylink"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@AdminRightsCheck
async def cmd_partylink(cli, message: Message, _, chat_id: int):
    """Link partner group VC to mirror active playback from this group."""
    orig_cid = message.chat.id
    cmd = message.command[0].lower()
    arg = message.command[1].strip() if len(message.command or []) > 1 else ""

    if cmd == "unpartylink" or arg.lower() in ("off", "unlink", "stop"):
        removed = unlink_party(orig_cid)
        return await message.reply_text(f"🔗 <b>ᴘᴀʀᴛʏ ʟɪɴᴋ ᴄʟᴇᴀʀᴇᴅ</b> (<code>{removed}</code> ᴜɴʟɪɴᴋᴇᴅ).", parse_mode=ParseMode.HTML)

    if not arg or arg.lower() == "status":
        st = get_party_status(orig_cid)
        return await message.reply_text(
            f"🔗 <b>ᴄʀᴏss-ɢʀᴏᴜᴘ ᴘᴀʀᴛʏ ʟɪɴᴋ</b>\n\n"
            f"• <b>ᴍɪʀʀᴏʀɪɴɢ ᴛᴏ :</b> <code>{st['hosting_to'] or 'None'}</code>\n"
            f"• <b>ғᴏʟʟᴏᴡɪɴɢ ʜᴏsᴛ :</b> <code>{st['following_host'] or 'None'}</code>\n\n"
            "• <b>ᴜsᴀɢᴇ :</b> <code>/partylink -100partnerchatid</code> | <code>/partylink off</code>",
            parse_mode=ParseMode.HTML,
        )

    if not arg.lstrip("-").isdigit():
        return await message.reply_text("❌ ᴘʀᴏᴠɪᴅᴇ ᴀ ᴠᴀʟɪᴅ ɢʀᴏᴜᴘ ᴄʜᴀᴛ ɪᴅ (e.g. <code>-1001234567890</code>).", parse_mode=ParseMode.HTML)
    partner_id = int(arg)
    uid = message.from_user.id if message.from_user else 0
    if uid not in SUDOERS:
        if not uid:
            return await message.reply_text("❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ᴠᴇʀɪғʏ ᴘᴀʀᴛɴᴇʀ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴ ʀɪɢʜᴛs.</b>", parse_mode=ParseMode.HTML)
        try:
            member = await app.get_chat_member(partner_id, uid)
            priv = getattr(member, "privileges", None)
            if not (
                member.status == ChatMemberStatus.OWNER
                or (
                    member.status == ChatMemberStatus.ADMINISTRATOR
                    and priv
                    and getattr(priv, "can_manage_video_chats", False)
                )
            ):
                return await message.reply_text(
                    "❌ <b>ʏᴏᴜ ᴍᴜsᴛ ʙᴇ ᴀ ᴠᴄ ᴀᴅᴍɪɴ ɪɴ ᴛʜᴇ ᴘᴀʀᴛɴᴇʀ ɢʀᴏᴜᴘ ᴛᴏ ʟɪɴᴋ ᴘᴀʀᴛɪᴇs.</b>",
                    parse_mode=ParseMode.HTML,
                )
        except Exception:
            return await message.reply_text(
                "❌ <b>ᴄᴏᴜʟᴅ ɴᴏᴛ ᴠᴇʀɪғʏ ʏᴏᴜʀ ᴀᴅᴍɪɴ ʀɪɢʜᴛs ɪɴ ᴛʜᴇ ᴘᴀʀᴛɴᴇʀ ɢʀᴏᴜᴘ.</b>",
                parse_mode=ParseMode.HTML,
            )
    ok, msg = link_party(orig_cid, partner_id)
    return await message.reply_text(f"{'✅' if ok else '❌'} <code>{html.escape(msg)}</code>", parse_mode=ParseMode.HTML)
