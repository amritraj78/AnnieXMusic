# Authored By Certified Coders © 2025
import asyncio
import contextlib
import csv
import io
import os
import tempfile
from pyrogram import filters
from pyrogram.errors import FloodWait, RPCError
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from AnnieXMedia import app
from AnnieXMedia.utils.admin_check import is_admin
from AnnieXMedia.utils.admin_filters import admin_filter
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from config import BANNED_USERS

_MAX_EXPORT_MEMBERS = 50000


def _csv_safe(value: str) -> str:
    """Neutralize spreadsheet formula injection in CSV exports."""
    s = str(value or "Unknown").replace("\r", " ").replace("\n", " ")
    if s.startswith(("=", "+", "-", "@", "\t")):
        return "'" + s
    return s


async def _export_members_to_tempfile(chat_id: int, processing_msg, fmt: str) -> tuple[str | None, int]:
    suffix = ".csv" if fmt == "csv" else ".txt"
    buf = io.StringIO()
    count = 0
    writer = csv.DictWriter(buf, fieldnames=["username", "userid"]) if fmt == "csv" else None
    if writer:
        writer.writeheader()
    try:
        async for member in app.get_chat_members(chat_id):
            if not member.user:
                continue
            uname = member.user.username or member.user.first_name or "Unknown"
            if writer:
                writer.writerow({"username": _csv_safe(uname), "userid": member.user.id})
            else:
                buf.write(f"{uname} - {member.user.id}\n")
            count += 1
            if count >= _MAX_EXPORT_MEMBERS:
                break
            if count % 250 == 0:
                try:
                    await processing_msg.edit_text(f"Collected {count} members so far...")
                except FloodWait as e:
                    await asyncio.sleep(min(int(getattr(e, "value", 2) or 2), 8))
                except Exception:
                    pass
    except FloodWait as fw:
        await asyncio.sleep(min(int(getattr(fw, "value", 2) or 2), 10))
    except RPCError:
        pass

    if count == 0:
        return None, 0

    payload = buf.getvalue()

    def _write_tmp() -> str:
        fd, p = tempfile.mkstemp(prefix="members_", suffix=suffix)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(payload)
        return p

    tmp_path = await asyncio.to_thread(_write_tmp)
    return tmp_path, count


@app.on_message(filters.command("user") & filters.group & admin_filter & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def user_command(_, message):
    keyboard = InlineKeyboardMarkup(
        [[
            InlineKeyboardButton("CSV", callback_data="members_csv"),
            InlineKeyboardButton("TXT", callback_data="members_txt"),
        ]]
    )
    await message.reply_text(
        "In which format do you want the members list?",
        reply_markup=keyboard,
    )


@app.on_callback_query(filters.regex("^members_") & ~BANNED_USERS)
@capture_callback_err
async def members_format_callback(_, callback_query):
    if not callback_query.message or not callback_query.message.chat:
        return
    if not await is_admin(callback_query):
        return await callback_query.answer("Only admins can export members list.", show_alert=True)
    format_choice = callback_query.data.split("_", 1)[1].lower()
    await callback_query.answer()

    with contextlib.suppress(Exception):
        await callback_query.message.edit_reply_markup(reply_markup=None)

    processing_msg = await callback_query.message.reply_text("Collecting members, please wait...")
    chat_id = callback_query.message.chat.id
    tmp_path = None
    try:
        tmp_path, count = await _export_members_to_tempfile(chat_id, processing_msg, format_choice)
        if count == 0:
            with contextlib.suppress(Exception):
                await processing_msg.edit_text("⚠️ Could not fetch any chat members to export.")
            return
        file_name = "members.csv" if format_choice == "csv" else "members.txt"
        caption_text = (
            "Here is the list of chat members in CSV format."
            if format_choice == "csv"
            else "Here is the list of chat members in TXT format."
        )
        try:
            await app.send_document(
                chat_id,
                document=tmp_path,
                caption=caption_text,
                file_name=file_name,
            )
        except FloodWait as fw:
            await asyncio.sleep(min(int(getattr(fw, "value", 2) or 2), 10))
            await app.send_document(
                chat_id,
                document=tmp_path,
                caption=caption_text,
                file_name=file_name,
            )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                await asyncio.to_thread(os.remove, tmp_path)
    with contextlib.suppress(Exception):
        await processing_msg.delete()
    with contextlib.suppress(Exception):
        await callback_query.message.delete()
