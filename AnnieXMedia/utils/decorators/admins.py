# Authored By Certified Coders © 2025
import functools
import html
from pyrogram.enums import ChatMemberStatus, ChatMembersFilter, ChatType, ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS, db
from AnnieXMedia.utils.database import (
    get_authuser_names,
    get_cmode,
    get_lang,
    get_upvote_count,
    is_active_chat,
    is_autoadmin_sync,
    is_maintenance,
    is_nonadmin_chat,
    is_skipmode,
)
from config import SUPPORT_CHAT, adminlist, confirmer
from strings import get_string

from ..formatters import alpha_to_int, int_to_alpha

_UPVOTE_CMD_MAP = {
    "skip": "Skip",
    "next": "Skip",
    "stop": "Stop",
    "end": "Stop",
    "pause": "Pause",
    "resume": "Resume",
    "shuffle": "Shuffle",
    "loop": "Loop",
    "mute": "Mute",
    "unmute": "Unmute",
    "replay": "Replay",
}


async def _ensure_adminlist(chat_id: int) -> list[int]:
    """Return cached admin/auth user IDs for `chat_id`, populating from Telegram on cold cache."""
    cached = adminlist.get(chat_id)
    if cached is not None:
        return cached
    ids: list[int] = []
    try:
        async for member in app.get_chat_members(
            chat_id, filter=ChatMembersFilter.ADMINISTRATORS
        ):
            user = getattr(member, "user", None)
            if not user:
                continue
            if member.status == ChatMemberStatus.OWNER or (
                member.privileges and member.privileges.can_manage_video_chats
            ):
                ids.append(user.id)
        for tok in await get_authuser_names(chat_id):
            try:
                ids.append(await alpha_to_int(tok))
            except Exception:
                continue
    except Exception:
        return []
    if len(adminlist) > 2048:
        for old_k in list(adminlist.keys())[:512]:
            adminlist.pop(old_k, None)
    adminlist[chat_id] = ids
    return ids


async def _try_live_admin_refresh(chat_id: int, uid: int) -> bool:
    """Live-verify newly promoted group admins when Auto-Admin-Sync is ON so /reload isn't needed."""
    if not uid or not chat_id or chat_id >= 0:
        return False
    try:
        if not await is_autoadmin_sync():
            return False
        mem = await app.get_chat_member(chat_id, uid)
        if mem and (
            mem.status == ChatMemberStatus.OWNER
            or (mem.status == ChatMemberStatus.ADMINISTRATOR and bool(mem.privileges and mem.privileges.can_manage_video_chats))
        ):
            cur = adminlist.setdefault(chat_id, [])
            if uid not in cur:
                cur.append(uid)
            return True
    except Exception:
        pass
    return False


async def _is_anon_group_owner(message) -> bool:
    """Allow anonymous group owners/admins posting as chat itself when Auto-Admin-Sync is ON."""
    if not (message.sender_chat and message.chat and message.sender_chat.id == message.chat.id):
        return False
    try:
        return await is_autoadmin_sync()
    except Exception:
        return False


def AdminRightsCheck(mystic):
    @functools.wraps(mystic)
    async def wrapper(client, message):
        if await is_maintenance() is False:
            if not message.from_user or message.from_user.id not in SUDOERS:
                return await message.reply_text(
                    text=f"{app.mention} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ, ᴠɪsɪᴛ <a href={html.escape(SUPPORT_CHAT)}>sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a> ғᴏʀ ᴋɴᴏᴡɪɴɢ ᴛʜᴇ ʀᴇᴀsᴏɴ.",
                    parse_mode=ParseMode.HTML,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )

        try:
            await message.delete()
        except Exception:
            pass

        try:
            language = await get_lang(message.chat.id)
            _ = get_string(language)
        except Exception:
            _ = get_string("en")
        if message.sender_chat and not await _is_anon_group_owner(message):
            upl = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            text="ʜᴏᴡ ᴛᴏ ғɪx ?",
                            callback_data="AnonymousAdmin",
                        ),
                    ]
                ]
            )
            return await message.reply_text(_["general_3"], reply_markup=upl)
        if message.command and message.command[0][0] == "c":
            chat_id = await get_cmode(message.chat.id)
            if chat_id is None:
                return await message.reply_text(_["setting_7"])
            try:
                await app.get_chat(chat_id)
            except Exception:
                return await message.reply_text(_["cplay_4"])
        else:
            chat_id = message.chat.id
        if not await is_active_chat(chat_id):
            return await message.reply_text(_["general_5"])
        is_non_admin = await is_nonadmin_chat(message.chat.id)
        if not is_non_admin and not await _is_anon_group_owner(message):
            uid = message.from_user.id if message.from_user else 0
            if uid not in SUDOERS:
                admins = await _ensure_adminlist(message.chat.id)
                if (not admins or uid not in admins) and not await _try_live_admin_refresh(message.chat.id, uid):
                    if not admins:
                        return await message.reply_text(_["admin_13"])
                    if await is_skipmode(message.chat.id):
                        upvote = await get_upvote_count(message.chat.id)
                        text = f"""<b>ᴀᴅᴍɪɴ ʀɪɢʜᴛs ɴᴇᴇᴅᴇᴅ</b>

ʀᴇғʀᴇsʜ ᴀᴅᴍɪɴ ᴄᴀᴄʜᴇ ᴠɪᴀ : /reload

» {upvote} ᴠᴏᴛᴇs ɴᴇᴇᴅᴇᴅ ғᴏʀ ᴘᴇʀғᴏʀᴍɪɴɢ ᴛʜɪs ᴀᴄᴛɪᴏɴ."""

                        command = (message.command[0] if message.command else "skip").lower()
                        if command.startswith("c"):
                            command = command[1:]
                        MODE = _UPVOTE_CMD_MAP.get(command)
                        if not MODE:
                            return await message.reply_text(_["admin_14"])
                        upl = InlineKeyboardMarkup(
                            [
                                [
                                    InlineKeyboardButton(
                                        text="ᴠᴏᴛᴇ",
                                        callback_data=f"UpVote|{chat_id}_{MODE}",
                                    ),
                                ]
                            ]
                        )
                        if chat_id not in confirmer:
                            confirmer[chat_id] = {}
                        elif len(confirmer[chat_id]) > 50:
                            confirmer[chat_id].clear()
                        try:
                            vidid = db[chat_id][0]["vidid"]
                            file = db[chat_id][0]["file"]
                        except Exception:
                            return await message.reply_text(_["admin_14"])
                        senn = await message.reply_text(text, reply_markup=upl)
                        if senn:
                            confirmer[chat_id][senn.id] = {
                                "vidid": vidid,
                                "file": file,
                            }
                        return
                    return await message.reply_text(_["admin_14"])

        return await mystic(client, message, _, chat_id)

    return wrapper


def AdminActual(mystic):
    @functools.wraps(mystic)
    async def wrapper(client, message):
        if await is_maintenance() is False:
            if not message.from_user or message.from_user.id not in SUDOERS:
                return await message.reply_text(
                    text=f"{app.mention} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ, ᴠɪsɪᴛ <a href={html.escape(SUPPORT_CHAT)}>sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a> ғᴏʀ ᴋɴᴏᴡɪɴɢ ᴛʜᴇ ʀᴇᴀsᴏɴ.",
                    parse_mode=ParseMode.HTML,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )

        try:
            await message.delete()
        except Exception:
            pass

        try:
            language = await get_lang(message.chat.id)
            _ = get_string(language)
        except Exception:
            _ = get_string("en")
        if message.sender_chat:
            if not await _is_anon_group_owner(message):
                upl = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                text="ʜᴏᴡ ᴛᴏ ғɪx ?",
                                callback_data="AnonymousAdmin",
                            ),
                        ]
                    ]
                )
                return await message.reply_text(_["general_3"], reply_markup=upl)
        elif not message.from_user or message.from_user.id not in SUDOERS:
            if not message.from_user:
                return await message.reply_text(_["general_4"])
            try:
                cmem = await app.get_chat_member(message.chat.id, message.from_user.id)
            except Exception:
                return
            is_owner = cmem.status == ChatMemberStatus.OWNER
            has_vc = bool(cmem.privileges and cmem.privileges.can_manage_video_chats)
            if not (is_owner or has_vc):
                return await message.reply(_["general_4"])
        return await mystic(client, message, _)

    return wrapper


def ActualAdminCB(mystic):
    @functools.wraps(mystic)
    async def wrapper(client, CallbackQuery):
        if not CallbackQuery.from_user or not CallbackQuery.message:
            return await CallbackQuery.answer("Action not allowed.", show_alert=True)
        if await is_maintenance() is False:
            if CallbackQuery.from_user.id not in SUDOERS:
                bot_label = getattr(app, "name", None) or "Bot"
                return await CallbackQuery.answer(
                    f"{bot_label} ɪs ᴜɴᴅᴇʀ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ, ᴠɪsɪᴛ sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ ғᴏʀ ᴋɴᴏᴡɪɴɢ ᴛʜᴇ ʀᴇᴀsᴏɴ.",
                    show_alert=True,
                )
        try:
            language = await get_lang(CallbackQuery.message.chat.id)
            _ = get_string(language)
        except Exception:
            _ = get_string("en")
        if CallbackQuery.message.chat.type == ChatType.PRIVATE:
            return await mystic(client, CallbackQuery, _)
        if CallbackQuery.from_user.id in SUDOERS:
            return await mystic(client, CallbackQuery, _)
        is_non_admin = await is_nonadmin_chat(CallbackQuery.message.chat.id)
        if not is_non_admin:
            has_vc_priv = False
            try:
                mem = await app.get_chat_member(
                    CallbackQuery.message.chat.id,
                    CallbackQuery.from_user.id,
                )
                if mem and (
                    mem.status == ChatMemberStatus.OWNER
                    or (mem.privileges and mem.privileges.can_manage_video_chats)
                ):
                    has_vc_priv = True
            except Exception:
                has_vc_priv = False
            if not has_vc_priv:
                token = await int_to_alpha(CallbackQuery.from_user.id)
                _check = await get_authuser_names(CallbackQuery.message.chat.id)
                if token not in _check:
                    try:
                        return await CallbackQuery.answer(
                            _["general_4"],
                            show_alert=True,
                        )
                    except Exception:
                        return
        return await mystic(client, CallbackQuery, _)

    return wrapper
