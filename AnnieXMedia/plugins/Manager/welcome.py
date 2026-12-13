# Authored By Certified Coders © 2025
import asyncio
import html
import os
import uuid
from collections import OrderedDict
from functools import lru_cache
from pyrogram import filters, enums
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup, Message
from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.mongo.welcomedb import is_on, set_state, bump, cool, auto_on
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS

BG_PATH = "AnnieXMedia/assets/annie/welcome.png"
FALLBACK_PIC = "AnnieXMedia/assets/upic.png"
FONT_PATH = "AnnieXMedia/assets/annie/Arimo.ttf"

BTN_VIEW = "๏ ᴠɪᴇᴡ ɴᴇᴡ ᴍᴇᴍʙᴇʀ ๏"
BTN_ADD = "๏ ᴋɪᴅɴᴀᴘ ᴍᴇ ๏"

CAPTION_TXT = """
<b>❅────✦ ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ ✦────❅
{chat_title}
▰▰▰▰▰▰▰▰▰▰▰▰▰
➻ Nᴀᴍᴇ ✧ {mention}
➻ Iᴅ ✧ <code>{uid}</code>
➻ Usᴇʀɴᴀᴍᴇ ✧ @{uname}
➻ Tᴏᴛᴀʟ Mᴇᴍʙᴇʀs ✧ {count}
▰▰▰▰▰▰▰▰▰▰▰▰▰
❅─────✧❅✦❅✧─────❅</b>
"""

JOIN_THRESHOLD = 20
TIME_WINDOW = 10
COOL_MINUTES = 5
WELCOME_LIMIT = 5
MAX_TRACKED_CHATS = 2000

last_messages: OrderedDict[int, list] = OrderedDict()

@lru_cache(maxsize=1)
def _cached_bg_base():
    from PIL import Image

    with Image.open(BG_PATH) as raw_bg:
        return raw_bg.convert("RGBA")


def cached_bg():
    return _cached_bg_base().copy()


@lru_cache(maxsize=4)
def cached_font(size=65):
    from PIL import ImageFont

    return ImageFont.truetype(FONT_PATH, size)

def circle(im, size=(835, 839)):
    from PIL import Image, ImageDraw

    im = im.resize(size, Image.LANCZOS).convert("RGBA")
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, *size), fill=255)
    im.putalpha(mask)
    mask.close()
    return im

def build_pic(av, fn, uid, un):
    from PIL import Image, ImageDraw

    os.makedirs("downloads", exist_ok=True)
    bg = cached_bg()
    avatar = None
    try:
        with Image.open(av) as raw_avatar:
            avatar = circle(raw_avatar)
        bg.paste(avatar, (1887, 390), avatar)
        d = ImageDraw.Draw(bg)
        f = cached_font()
        d.text((421, 715), fn, fill=(242, 242, 242), font=f)
        d.text((270, 1005), str(uid), fill=(242, 242, 242), font=f)
        d.text((570, 1308), un, fill=(242, 242, 242), font=f)
        tok = uuid.uuid4().hex[:8]
        path = f"downloads/welcome_{uid}_{tok}.png"
        bg.save(path)
        return path
    finally:
        if avatar is not None:
            avatar.close()
        bg.close()

async def safe_send(func, *args, **kwargs):
    try:
        return await func(*args, **kwargs)
    except Exception:
        return None

def _welcome_markup(cid: int, cur: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⚡ ᴇɴᴀʙʟᴇ", callback_data=f"wctog|{cid}|1"),
                InlineKeyboardButton("⛔ ᴅɪꜱᴀʙʟᴇᴅ" if not cur else "⏸ ᴅɪꜱᴀʙʟᴇ", callback_data=f"wctog|{cid}|0"),
            ],
            [
                InlineKeyboardButton("🔙 ʙᴀᴄᴋ", callback_data="auto_panel|back_cmd|0"),
                InlineKeyboardButton("✖ ᴄʟᴏꜱᴇ", callback_data="close"),
            ],
        ]
    )


@app.on_message(filters.command("welcome") & filters.group & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def toggle(client, m: Message):
    cur = await is_on(m.chat.id)
    if len(m.command) != 2:
        lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if cur else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
        return await m.reply_text(
            f"👋 <b>ᴡᴇʟᴄᴏᴍᴇ ɢʀᴇᴇᴛɪɴɢꜱ :</b> <code>{lbl}</code>\n"
            "• <b>ᴜꜱᴀɢᴇ :</b> <code>/welcome on</code> | <code>/welcome off</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_welcome_markup(m.chat.id, cur),
        )
    is_anon = bool(m.sender_chat and m.chat and m.sender_chat.id == m.chat.id)
    if not is_anon:
        user_id = m.from_user.id if m.from_user else None
        if not user_id:
            return
        try:
            u = await client.get_chat_member(m.chat.id, user_id)
        except Exception:
            return
        if user_id not in SUDOERS and u.status not in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER):
            return await m.reply_text(
                "<b>⛔ ꜱᴏʀʀʏ, ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴄʜᴀɴɢᴇ ᴡᴇʟᴄᴏᴍᴇ ɴᴏᴛɪꜰɪᴄᴀᴛɪᴏɴꜱ.</b>",
                parse_mode=ParseMode.HTML,
            )
    raw_flag = m.command[1].lower()
    if raw_flag in ("on", "enable", "1", "yes"):
        flag = "on"
    elif raw_flag in ("off", "disable", "0", "no"):
        flag = "off"
    else:
        return await m.reply_text(
            "• <b>ᴜꜱᴀɢᴇ :</b> <code>/welcome on</code> | <code>/welcome off</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_welcome_markup(m.chat.id, cur),
        )
    await set_state(m.chat.id, flag)
    new_cur = flag == "on"
    await m.reply_text(
        f"👋 <b>{'ᴇɴᴀʙʟᴇᴅ' if new_cur else 'ᴅɪꜱᴀʙʟᴇᴅ'} ᴡᴇʟᴄᴏᴍᴇ ɪɴ {html.escape(m.chat.title or 'Chat')}</b>",
        parse_mode=ParseMode.HTML,
        reply_markup=_welcome_markup(m.chat.id, new_cur),
    )


@app.on_callback_query(filters.regex(r"^wctog\|(-?\d+)\|(0|1)$") & ~BANNED_USERS)
@capture_callback_err
async def cb_welcome_toggle(client, cb: CallbackQuery):
    parts = cb.data.split("|")
    cid, target = int(parts[1]), parts[2] == "1"
    uid = cb.from_user.id if cb.from_user else 0
    if uid not in SUDOERS:
        if not uid:
            return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
        try:
            u = await client.get_chat_member(cid, uid)
            if u.status not in (enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER):
                return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
        except Exception:
            return await cb.answer("⛔ ᴏɴʟʏ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴꜱ ᴄᴀɴ ᴛᴏɢɢʟᴇ.", show_alert=True)
    await set_state(cid, "on" if target else "off")
    await cb.answer(f"ᴡᴇʟᴄᴏᴍᴇ: {'ᴏɴ' if target else 'ᴏꜰꜰ'}")
    try:
        lbl = "✅ ᴇɴᴀʙʟᴇᴅ" if target else "⛔ ᴅɪꜱᴀʙʟᴇᴅ"
        await cb.edit_message_text(
            f"👋 <b>ᴡᴇʟᴄᴏᴍᴇ ɢʀᴇᴇᴛɪɴɢꜱ :</b> <code>{lbl}</code>\n"
            "• <b>ᴜꜱᴀɢᴇ :</b> <code>/welcome on</code> | <code>/welcome off</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=_welcome_markup(cid, target),
        )
    except Exception:
        pass

@app.on_chat_member_updated(filters.group, group=-3)
@capture_err
async def welcome(client, update: ChatMemberUpdated):
    new = update.new_chat_member
    old = update.old_chat_member
    cid = update.chat.id

    was_member = bool(
        old
        and (
            old.status in (enums.ChatMemberStatus.MEMBER, enums.ChatMemberStatus.ADMINISTRATOR, enums.ChatMemberStatus.OWNER)
            or (old.status == enums.ChatMemberStatus.RESTRICTED and getattr(old, "is_member", True))
        )
    )
    is_now_member = bool(
        new
        and (
            new.status == enums.ChatMemberStatus.MEMBER
            or (new.status == enums.ChatMemberStatus.RESTRICTED and getattr(new, "is_member", True))
        )
    )
    if not is_now_member or was_member:
        return

    user = new.user
    if not user or user.is_bot:
        return

    if not hasattr(client, "cached_me"):
        try:
            client.cached_me = await client.get_me()
        except Exception:
            return
    me = client.cached_me
    if user.id == me.id:
        return

    if not await is_on(cid):
        if await auto_on(cid):
            await safe_send(client.send_message, cid, "<b>ᴡᴇʟᴄᴏᴍᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ʀᴇ-ᴇɴᴀʙʟᴇᴅ.</b>", parse_mode=ParseMode.HTML)
        else:
            return

    try:
        await client.get_chat_member(cid, me.id)
    except Exception:
        return

    burst = await bump(cid, TIME_WINDOW)
    if burst >= JOIN_THRESHOLD:
        minutes = min(60, COOL_MINUTES + max(0, burst - JOIN_THRESHOLD) * 2)
        await cool(cid, minutes)
        await safe_send(
            client.send_message,
            cid,
            f"<b>ᴍᴀꜱꜱɪᴠᴇ ᴊᴏɪɴ ᴅᴇᴛᴇᴄᴛᴇᴅ (x{burst}). ᴡᴇʟᴄᴏᴍᴇ ᴍᴇꜱꜱᴀɢᴇꜱ ᴅɪꜱᴀʙʟᴇᴅ ꜰᴏʀ {minutes} ᴍɪɴᴜᴛᴇꜱ.</b>",
            parse_mode=ParseMode.HTML,
        )
        return

    file_id = None
    if user.photo and hasattr(user.photo, "big_file_id"):
        file_id = user.photo.big_file_id

    tok = uuid.uuid4().hex[:8]
    avatar_coro = (
        safe_send(client.download_media, file_id, file_name=f"downloads/pp_{user.id}_{tok}.png")
        if file_id
        else asyncio.sleep(0, result=None)
    )
    avatar, members_raw = await asyncio.gather(
        avatar_coro,
        safe_send(client.get_chat_members_count, cid),
    )
    if not avatar:
        avatar = FALLBACK_PIC

    img = None
    try:
        try:
            img = await asyncio.to_thread(
                build_pic, avatar, user.first_name or "User", user.id, user.username or "No Username"
            )
        except Exception:
            img = FALLBACK_PIC if os.path.isfile(FALLBACK_PIC) else None

        members = members_raw or "?"

        caption = CAPTION_TXT.format(
            chat_title=html.escape((update.chat.title or "Chat")[:120]),
            mention=user.mention,
            uid=user.id,
            uname=html.escape((user.username or "No Username")[:64]),
            count=members
        )
        if len(caption) > 1024:
            caption = CAPTION_TXT.format(
                chat_title=html.escape((update.chat.title or "Chat")[:60]),
                mention=html.escape((user.first_name or "User")[:48]),
                uid=user.id,
                uname=html.escape((user.username or "No Username")[:32]),
                count=members,
            )[:1024]
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(BTN_VIEW, url=f"tg://openmessage?user_id={user.id}")],
            [InlineKeyboardButton(BTN_ADD, url=f"https://t.me/{me.username}?startgroup=true")],
        ])

        if img:
            sent = await safe_send(
                client.send_photo,
                cid,
                img,
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
        else:
            sent = await safe_send(
                client.send_message,
                cid,
                caption,
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )

        if sent:
            msgs = last_messages.setdefault(cid, [])
            msgs.append((cid, sent.id))
            last_messages.move_to_end(cid)
            if len(msgs) > WELCOME_LIMIT:
                old_cid, old_mid = msgs.pop(0)
                await safe_send(client.delete_messages, old_cid, old_mid)
            while len(last_messages) > MAX_TRACKED_CHATS:
                last_messages.popitem(last=False)
    finally:
        assets_dir = os.path.abspath("AnnieXMedia/assets")
        for path in (avatar, img):
            if path and os.path.exists(path) and not os.path.abspath(path).startswith(assets_dir):
                try:
                    await asyncio.to_thread(os.remove, path)
                except Exception:
                    pass
