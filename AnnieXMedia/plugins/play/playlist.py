# Authored By Certified Coders © 2025
"""Import Spotify/YouTube Playlists (/importplaylist) & Play Saved Library (/playplaylist)."""
import asyncio
import contextlib
import html

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import Message
from youtubesearchpython.aio import VideosSearch

import config
from AnnieXMedia import Spotify, YouTube, app
from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import get_authuser_names, get_cmode, get_lang, get_playtype, is_maintenance
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.formatters import int_to_alpha
from config import BANNED_USERS, OWNER_ID
from strings import get_string

playlistsdb = mongodb.user_playlists
_MAX_IMPORT_TRACKS = 20


@app.on_message(filters.command(["importplaylist", "saveplaylist"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_importplaylist(_, message: Message):
    """Import tracks from a public Spotify/YouTube playlist into personal Saved Library."""
    if not message.from_user:
        return
    uid = message.from_user.id
    from AnnieXMedia.utils.database import is_maintenance

    if await is_maintenance() is False and uid not in SUDOERS:
        return await message.reply_text(f"{app.mention} is under maintenance.", parse_mode=ParseMode.HTML)
    url = message.command[1].strip() if len(message.command or []) > 1 else ""
    if not url or not url.startswith(("http://", "https://")):
        return await message.reply_text(
            "📥 <b>ᴜsᴀɢᴇ :</b> <code>/importplaylist &lt;spotify or youtube playlist url&gt;</code>\n"
            "<i>ɪᴍᴘᴏʀᴛs ᴜᴘ ᴛᴏ 20 ᴛʀᴀᴄᴋs ɪɴᴛᴏ ʏᴏᴜʀ sʜᴀʀᴇᴅ ᴍɪɴɪ ᴀᴘᴘ &amp; ʙᴏᴛ sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ.</i>",
            parse_mode=ParseMode.HTML,
        )

    status = await message.reply_text("📥 <b>ɪᴍᴘᴏʀᴛɪɴɢ ᴘʟᴀʏʟɪsᴛ ᴛʀᴀᴄᴋs...</b>", parse_mode=ParseMode.HTML)
    resolved_items = []

    if await Spotify.valid(url):
        if not config.SPOTIFY_CLIENT_ID or not config.SPOTIFY_CLIENT_SECRET:
            return await status.edit_text("❌ <b>sᴘᴏᴛɪғʏ ᴀᴘɪ ɪs ɴᴏᴛ ᴄᴏɴғɪɢᴜʀᴇᴅ ᴏɴ ᴛʜɪs ʙᴏᴛ.</b>", parse_mode=ParseMode.HTML)
        try:
            if "playlist" in url.lower():
                queries, _ = await Spotify.playlist(url)
            elif "album" in url.lower():
                queries, _ = await Spotify.album(url)
            elif "artist" in url.lower():
                queries, _ = await Spotify.artist(url)
            else:
                queries = []
            pl_sem = asyncio.Semaphore(5)

            async def _search_sp(q: str):
                async with pl_sem:
                    with contextlib.suppress(Exception):
                        res = await asyncio.wait_for(VideosSearch(q, limit=1).next(), timeout=6.0)
                        r_list = (res or {}).get("result") or []
                        if r_list and r_list[0].get("id"):
                            item = r_list[0]
                            vid = str(item["id"])
                            return {
                                "vidid": vid,
                                "title": str(item.get("title") or q)[:120],
                                "duration": str(item.get("duration") or "3:30")[:16],
                                "thumb": f"https://img.youtube.com/vi/{vid}/hqdefault.jpg",
                                "link": f"https://www.youtube.com/watch?v={vid}",
                            }
                return None

            found = await asyncio.gather(*(_search_sp(q) for q in (queries or [])[:_MAX_IMPORT_TRACKS]))
            resolved_items = [x for x in found if x]
        except Exception:
            resolved_items = []
    elif await YouTube.exists(url) and ("playlist" in url.lower() or "list=" in url.lower()):
        try:
            vid_list = await YouTube.playlist(url, _MAX_IMPORT_TRACKS, uid)
            pl_sem = asyncio.Semaphore(5)

            async def _lookup_yt(vid: str):
                async with pl_sem:
                    with contextlib.suppress(Exception):
                        det, resolved_vid = await YouTube.track(vid, videoid=True)
                        if det and resolved_vid:
                            return {
                                "vidid": resolved_vid,
                                "title": str(det.get("title") or resolved_vid)[:120],
                                "duration": str(det.get("duration_min") or "3:30")[:16],
                                "thumb": f"https://img.youtube.com/vi/{resolved_vid}/hqdefault.jpg",
                                "link": f"https://www.youtube.com/watch?v={resolved_vid}",
                            }
                return None

            found = await asyncio.gather(*(_lookup_yt(v) for v in (vid_list or [])[:_MAX_IMPORT_TRACKS]))
            resolved_items = [x for x in found if x]
        except Exception:
            resolved_items = []
    else:
        return await status.edit_text(
            "❌ <b>ᴘʟᴇᴀsᴇ ᴘʀᴏᴠɪᴅᴇ ᴀ ᴠᴀʟɪᴅ ᴘᴜʙʟɪᴄ sᴘᴏᴛɪғʏ ᴏʀ ʏᴏᴜᴛᴜʙᴇ ᴘʟᴀʏʟɪsᴛ ᴜʀʟ.</b>",
            parse_mode=ParseMode.HTML,
        )

    if not resolved_items:
        return await status.edit_text("❌ <b>ɴᴏ ᴘʟᴀʏᴀʙʟᴇ ᴛʀᴀᴄᴋs ᴄᴏᴜʟᴅ ʙᴇ ʀᴇsᴏʟᴠᴇᴅ.</b>", parse_mode=ParseMode.HTML)

    existing_doc = await playlistsdb.find_one({"user_id": uid})
    old_tracks = [t for t in ((existing_doc or {}).get("tracks") or []) if isinstance(t, dict)]
    seen = set()
    merged = []
    for t in resolved_items + old_tracks:
        vid = str(t.get("vidid") or "")
        if vid and vid not in seen:
            seen.add(vid)
            merged.append(t)
    merged = merged[:50]

    await playlistsdb.update_one(
        {"user_id": uid},
        {"$set": {"tracks": merged, "updated_at": int(__import__("time").time())}},
        upsert=True,
    )
    await status.edit_text(
        f"✅ <b>ɪᴍᴘᴏʀᴛᴇᴅ <code>{len(resolved_items)}</code> ᴛʀᴀᴄᴋs ᴛᴏ ʏᴏᴜʀ sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ!</b>\n"
        f"• <b>ᴛᴏᴛᴀʟ sᴀᴠᴇᴅ :</b> <code>{len(merged)}/50</code>\n\n"
        "<i>ʀᴜɴ /playplaylist ɪɴ ᴀɴʏ ɢʀᴏᴜᴘ ᴏʀ ᴏᴘᴇɴ /app → Play → Saved Library!</i>",
        parse_mode=ParseMode.HTML,
    )


@app.on_message(filters.command(["playplaylist", "mylist"]) & filters.group & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_playplaylist(_, message: Message):
    """Queue up to 10 tracks from the user's Saved Library straight into group VC."""
    chat_id = message.chat.id
    _ = get_string(await get_lang(chat_id))
    if await is_maintenance() is False:
        if not message.from_user or message.from_user.id not in SUDOERS:
            return await message.reply_text(f"{app.mention} is under maintenance.", parse_mode=ParseMode.HTML)
    if message.sender_chat:
        return await message.reply_text(_["general_3"])
    if not message.from_user:
        return
    uid = message.from_user.id
    is_admin_u = uid == OWNER_ID or uid in SUDOERS
    if not is_admin_u:
        with contextlib.suppress(Exception):
            m = await app.get_chat_member(chat_id, uid)
            is_admin_u = m.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER)
        if not is_admin_u:
            tok = await int_to_alpha(uid)
            is_admin_u = tok in await get_authuser_names(chat_id)
    allowed = is_admin_u or (await get_playtype(chat_id) == "Everyone")
    if not allowed:
        return await message.reply_text("🚫 <b>ᴏɴʟʏ ᴀᴅᴍɪɴs ᴏʀ ᴀᴜᴛʜᴏʀɪᴢᴇᴅ ᴜsᴇʀs ᴄᴀɴ sᴛᴀʀᴛ ᴘʟᴀʏʟɪsᴛs ʜᴇʀᴇ.</b>", parse_mode=ParseMode.HTML)

    doc = await playlistsdb.find_one({"user_id": uid})
    tracks = list((doc or {}).get("tracks") or [])[:10]
    if not tracks:
        return await message.reply_text(
            "📭 <b>ʏᴏᴜʀ sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ ɪs ᴇᴍᴘᴛʏ.</b>\n<i>ᴜsᴇ /importplaylist &lt;url&gt; ᴏʀ sᴀᴠᴇ sᴏɴɢs ɪɴ /app!</i>",
            parse_mode=ParseMode.HTML,
        )

    status = await message.reply_text(
        f"▶️ <b>ǫᴜᴇᴜɪɴɢ <code>{len(tracks)}</code> sᴀᴠᴇᴅ ᴛʀᴀᴄᴋ(s) ɪɴᴛᴏ ᴠᴄ...</b>",
        parse_mode=ParseMode.HTML,
    )
    from AnnieXMedia.core.webapp_api import enqueue_track_batch

    vc_cid = await get_cmode(chat_id) or chat_id
    cnt, err = await enqueue_track_batch(
        vc_cid, uid, message.from_user.mention, tracks, max_count=10, original_chat_id=chat_id, bypass_fairqueue=is_admin_u
    )
    if cnt == 0:
        return await status.edit_text(
            f"❌ <b>ғᴀɪʟᴇᴅ ᴛᴏ ᴘʟᴀʏ ᴘʟᴀʏʟɪsᴛ :</b> <code>{html.escape(str(err or 'ᴜɴᴋɴᴏᴡɴ'))}</code>",
            parse_mode=ParseMode.HTML,
        )
    await status.edit_text(
        f"✅ <b>ǫᴜᴇᴜᴇᴅ <code>{cnt}</code> ᴛʀᴀᴄᴋ(s) ғʀᴏᴍ {message.from_user.mention}'s sᴀᴠᴇᴅ ʟɪʙʀᴀʀʏ!</b>",
        parse_mode=ParseMode.HTML,
    )
