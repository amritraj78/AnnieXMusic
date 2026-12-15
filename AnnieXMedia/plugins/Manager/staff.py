# Authored By Certified Coders © 2025
import asyncio
import html

from pyrogram import enums, filters
from pyrogram.enums import ChatMemberStatus, ChatType
from pyrogram.errors import ChannelInvalid, ChatAdminRequired, ChatWriteForbidden, FloodWait, RPCError
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS


def _in_group(msg: Message) -> bool:
    return bool(msg.chat and msg.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP, ChatType.FORUM))


def _mention_html(user) -> str:
    name = html.escape((user.first_name or "User").strip())
    return f'<a href="tg://user?id={user.id}">{name}</a>'


def _user_handle(user) -> str:
    return f"@{html.escape(user.username)}" if getattr(user, "username", None) else _mention_html(user)


async def _send_with_flood_retry(client, chat_id: int, text: str) -> None:
    try:
        await client.send_message(chat_id, text, parse_mode=enums.ParseMode.HTML)
    except FloodWait as e:
        await asyncio.sleep(min(int(e.value), 30))
        await client.send_message(chat_id, text, parse_mode=enums.ParseMode.HTML)


@app.on_message(filters.command(["admins", "staff"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def list_admins(client, message: Message):
    if not _in_group(message):
        return await message.reply_text(
            "⚠️ <i>Use this in a group or supergroup.</i>",
            parse_mode=enums.ParseMode.HTML,
        )
    for attempt in range(2):
        try:
            owners = []
            human_admins = []
            bot_admins = []

            async for member in client.get_chat_members(
                message.chat.id, filter=enums.ChatMembersFilter.ADMINISTRATORS
            ):
                if getattr(member, "privileges", None) and getattr(
                    member.privileges, "is_anonymous", False
                ):
                    continue

                user = member.user
                if not user:
                    continue
                if member.status == ChatMemberStatus.OWNER:
                    owners.append(user)
                elif user.is_bot:
                    bot_admins.append(user)
                else:
                    human_admins.append(user)

            title = html.escape(message.chat.title or "this chat")
            txt = f"🛡 <b>Group Staff — {title}</b>\n\n"

            owner_line = (
                _mention_html(owners[0])
                if owners
                else "<i>Hidden Owner</i>"
            )

            txt += f"<b>Owner</b>\n└ {owner_line}\n\n"

            txt += "<b>👤 Admins</b>\n"
            if not human_admins:
                txt += "└ <i>No human admins</i>\n"
            else:
                for i, adm in enumerate(human_admins):
                    branch = "└" if i == len(human_admins) - 1 else "├"
                    line = f"{branch} {_user_handle(adm)}\n"
                    if len(txt) + len(line) < 3800:
                        txt += line
                    else:
                        txt += "└ <i>... and more</i>\n"
                        break

            txt += "\n<b>🤖 Bot Admins</b>\n"
            if not bot_admins:
                txt += "└ <i>No bot admins</i>\n"
            else:
                for i, adm in enumerate(bot_admins):
                    branch = "└" if i == len(bot_admins) - 1 else "├"
                    line = f"{branch} {_user_handle(adm)}\n"
                    if len(txt) + len(line) < 3800:
                        txt += line
                    else:
                        txt += "└ <i>... and more</i>\n"
                        break

            total = len(owners) + len(human_admins) + len(bot_admins)
            txt += f"\n<b>Total Admins:</b> {total}"

            await _send_with_flood_retry(client, message.chat.id, txt)
            return
        except FloodWait as e:
            if attempt == 0:
                await asyncio.sleep(min(int(e.value), 30))
        except (ChannelInvalid, ChatAdminRequired):
            await message.reply_text(
                "❌ <i>I need admin rights to list admins here.</i>",
                parse_mode=enums.ParseMode.HTML,
            )
            return
        except (ChatWriteForbidden, RPCError):
            return


@app.on_message(filters.command("bots") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def list_bots(client, message: Message):
    if not _in_group(message):
        return await message.reply_text(
            "⚠️ <i>Use this in a group or supergroup.</i>",
            parse_mode=enums.ParseMode.HTML,
        )
    for attempt in range(2):
        try:
            bots = []

            async for b in client.get_chat_members(
                message.chat.id, filter=enums.ChatMembersFilter.BOTS
            ):
                if not b.user:
                    continue
                is_admin = b.status in (
                    ChatMemberStatus.ADMINISTRATOR,
                    ChatMemberStatus.OWNER,
                )
                bots.append((b.user, is_admin))

            title = html.escape(message.chat.title or "this chat")
            txt = f"🤖 <b>Bot List — {title}</b>\n\n<b>Bots</b>\n"

            if not bots:
                txt += "└ <i>No bots found</i>\n"
            else:
                for i, (bt, is_admin) in enumerate(bots):
                    branch = "└" if i == len(bots) - 1 else "├"
                    admin_flag = " <b>— Admin</b> 🛡" if is_admin else ""
                    line = f"{branch} {_user_handle(bt)}{admin_flag}\n"
                    if len(txt) + len(line) < 3800:
                        txt += line
                    else:
                        txt += "└ <i>... and more</i>\n"
                        break

            txt += f"\n<b>Total Bots:</b> {len(bots)}"

            await _send_with_flood_retry(client, message.chat.id, txt)
            return
        except FloodWait as e:
            if attempt == 0:
                await asyncio.sleep(min(int(e.value), 30))
        except (ChannelInvalid, ChatAdminRequired):
            await message.reply_text(
                "❌ <i>I need admin rights to list bots here.</i>",
                parse_mode=enums.ParseMode.HTML,
            )
            return
        except (ChatWriteForbidden, RPCError):
            return
