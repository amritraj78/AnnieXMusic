# Authored By Certified Coders © 2025
import contextlib
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import BANNED_USERS, OWNER_ID
from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.database import add_sudo, remove_sudo
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.extraction import extract_user

# ─── Add Sudo ─────────────────────────────────────────────

@app.on_message(filters.command(["addsudo"], prefixes=["/", "!"]) & filters.user(OWNER_ID) & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def add_sudo_user(client, message: Message, _):
    if not message.reply_to_message and len(message.command) != 2:
        return await message.reply_text(_["general_1"])

    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    if user.id in SUDOERS:
        return await message.reply_text(_["sudo_1"].format(user.mention), parse_mode=ParseMode.HTML)

    if await add_sudo(user.id):
        if user.id not in SUDOERS:
            SUDOERS.add(user.id)
        return await message.reply_text(_["sudo_2"].format(user.mention), parse_mode=ParseMode.HTML)

    await message.reply_text(_["sudo_8"])

# ─── Remove Sudo ───────────────────────────────────────────

@app.on_message(filters.command(["delsudo", "rmsudo"], prefixes=["/", "!"]) & filters.user(OWNER_ID) & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def remove_sudo_user(client, message: Message, _):
    if not message.reply_to_message and len(message.command) != 2:
        return await message.reply_text(_["general_1"])

    user = await extract_user(message)
    if not user:
        return await message.reply_text(_["general_1"])
    if user.id == OWNER_ID:
        return await message.reply_text("❌ Cannot remove the bot owner from sudoers.")
    if user.id not in SUDOERS:
        return await message.reply_text(_["sudo_3"].format(user.mention), parse_mode=ParseMode.HTML)

    if await remove_sudo(user.id):
        SUDOERS.discard(user.id)
        return await message.reply_text(_["sudo_4"].format(user.mention), parse_mode=ParseMode.HTML)

    await message.reply_text(_["sudo_8"])

# ─── Sudo List Entry ───────────────────────────────────────

@app.on_message(filters.command(["sudolist", "listsudo", "sudoers"], prefixes=["/", "!"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def sudoers_list(client, message: Message):
    keyboard = [[InlineKeyboardButton("๏ ᴠɪᴇᴡ sᴜᴅᴏʟɪsᴛ ๏", callback_data="sudo_list_view")]]
    reply_markup = InlineKeyboardMarkup(keyboard)

    caption = "<b>» ᴄʜᴇᴄᴋ sᴜᴅᴏ ʟɪsᴛ ʙʏ ɢɪᴠᴇɴ ʙᴇʟᴏᴡ ʙᴜᴛᴛᴏɴ.</b>\n\n<b>» ɴᴏᴛᴇ :</b> ᴏɴʟʏ sᴜᴅᴏ ᴜsᴇʀs ᴄᴀɴ ᴠɪᴇᴡ."
    try:
        await message.reply_video(
            video="https://files.catbox.moe/x7v3k6.mp4",
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup
        )
    except Exception:
        await message.reply_text(
            text=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup
        )

# ─── Callback: View Sudo List ──────────────────────────────

@app.on_callback_query(filters.regex("^sudo_list_view$"))
@capture_callback_err
async def view_sudo_list_callback(client, callback_query: CallbackQuery):
    if not callback_query.from_user or callback_query.from_user.id not in SUDOERS:
        return await callback_query.answer("ᴏɴʟʏ sᴜᴅᴏᴇʀs ᴀɴᴅ ᴏᴡɴᴇʀ ᴄᴀɴ ᴀᴄᴄᴇss ᴛʜɪs", show_alert=True)
    if not callback_query.message:
        return await callback_query.answer()
    with contextlib.suppress(Exception):
        await callback_query.answer()

    try:
        owner = await app.get_users(OWNER_ID)
        owner_mention = owner.mention
    except Exception:
        owner_mention = "Owner"
    caption = f"<b>˹ʟɪsᴛ ᴏғ ʙᴏᴛ ᴍᴏᴅᴇʀᴀᴛᴏʀs˼</b>\n\n<b>🌹Oᴡɴᴇʀ</b> ➥ {owner_mention}\n\n"
    keyboard = [[InlineKeyboardButton("๏ ᴠɪᴇᴡ ᴏᴡɴᴇʀ ๏", url=f"tg://openmessage?user_id={OWNER_ID}")]]

    is_media = bool(callback_query.message.photo or callback_query.message.video)
    max_len = 950 if is_media else 3900

    sudo_ids = [uid for uid in list(SUDOERS) if uid != OWNER_ID]
    users_map = {}
    for i in range(0, len(sudo_ids), 100):
        with contextlib.suppress(Exception):
            fetched = await app.get_users(sudo_ids[i : i + 100])
            if not isinstance(fetched, list):
                fetched = [fetched]
            for u in fetched:
                if u:
                    users_map[u.id] = u

    count = 0
    for user_id in sudo_ids:
        user = users_map.get(user_id)
        if not user:
            continue
        count += 1
        line = f"<b>🎁 Sᴜᴅᴏ {count} »</b> {user.mention}\n"
        if len(caption) + len(line) < max_len:
            caption += line
        if len(keyboard) < 95:
            keyboard.append([
                InlineKeyboardButton(f"๏ ᴠɪᴇᴡ sᴜᴅᴏ {count} ๏", url=f"tg://openmessage?user_id={user_id}")
            ])

    if count == 0:
        caption += "<i>No additional sudoers yet.</i>"

    keyboard.append([InlineKeyboardButton("๏ ʙᴀᴄᴋ ๏", callback_data="sudo_list_back")])
    try:
        if is_media:
            await callback_query.message.edit_caption(
                caption=caption, parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(keyboard)
            )
        else:
            await callback_query.message.edit_text(
                text=caption, parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(keyboard)
            )
    except Exception:
        pass

# ─── Callback: Back to List Menu ────────────────────────────

@app.on_callback_query(filters.regex("^sudo_list_back$"))
@capture_callback_err
async def back_to_sudo_list_menu(client, callback_query: CallbackQuery):
    if not callback_query.from_user or callback_query.from_user.id not in SUDOERS:
        return await callback_query.answer("ᴏɴʟʏ sᴜᴅᴏᴇʀs ᴀɴᴅ ᴏᴡɴᴇʀ ᴄᴀɴ ᴀᴄᴄᴇss ᴛʜɪs", show_alert=True)
    if not callback_query.message:
        return await callback_query.answer()
    try:
        await callback_query.answer()
    except Exception:
        pass
    keyboard = [[InlineKeyboardButton("๏ ᴠɪᴇᴡ sᴜᴅᴏʟɪsᴛ ๏", callback_data="sudo_list_view")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    caption = "<b>» ᴄʜᴇᴄᴋ sᴜᴅᴏ ʟɪsᴛ ʙʏ ɢɪᴠᴇɴ ʙᴇʟᴏᴡ ʙᴜᴛᴛᴏɴ.</b>\n\n<b>» ɴᴏᴛᴇ:</b>  ᴏɴʟʏ sᴜᴅᴏ ᴜsᴇʀs ᴄᴀɴ ᴠɪᴇᴡ."
    try:
        if callback_query.message.photo or callback_query.message.video:
            await callback_query.message.edit_caption(
                caption=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
        else:
            await callback_query.message.edit_text(
                text=caption,
                parse_mode=ParseMode.HTML,
                reply_markup=reply_markup,
            )
    except Exception:
        pass

# ─── Delete All Sudo ───────────────────────────────────────

@app.on_message(filters.command("delallsudo", prefixes=["/", "!"]) & filters.user(OWNER_ID) & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def remove_all_sudo_users(client, message: Message, _):
    removed_count = 0
    for user_id in list(SUDOERS):
        if user_id != OWNER_ID:
            if await remove_sudo(user_id):
                if user_id in SUDOERS:
                    SUDOERS.remove(user_id)
                removed_count += 1
    await message.reply_text(f"Removed {removed_count} users from the sudo list.")
