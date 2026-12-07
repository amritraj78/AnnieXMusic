# Authored By Certified Coders © 2025

import asyncio
import contextlib
import json
import os
import tempfile
import time
import zipfile
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.dir import BACKUP_DIR, get_app_storage_breakdown
from AnnieXMedia.core.mongo import mongodb
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.security import redact_secrets
from config import LOGGER_ID, OWNER_ID

_backup_lock = asyncio.Lock()
storage_backupsdb = mongodb.storage_backups


def _write_json(path: str, data: Any):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)


async def _dump_collection(collection, path: str) -> int:
    data = []
    async for doc in collection.find({}):
        doc.pop("_id", None)
        for key, value in list(doc.items()):
            if isinstance(value, datetime):
                doc[key] = value.isoformat()
        data.append(doc)
    if data:
        await asyncio.to_thread(_write_json, path, data)
    return len(data)


def _read_redacted_error_tail(max_chars: int = 8000) -> str:
    err_log = "ignored_errors.log"
    if not os.path.isfile(err_log):
        return ""
    try:
        sz = os.path.getsize(err_log)
        if sz <= 0:
            return ""
        with open(err_log, "r", encoding="utf-8", errors="replace") as f:
            if sz > max_chars:
                f.seek(max(0, sz - max_chars))
            return redact_secrets(f.read())
    except OSError:
        return ""


def _build_zip_archive(zip_path: str, source_dir: str):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _, files in os.walk(source_dir):
            for file in files:
                fp = os.path.join(root, file)
                arc = os.path.join("Annie", os.path.relpath(fp, source_dir))
                zf.write(fp, arc)


def _prepare_backup_dir() -> None:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for fname in os.listdir(BACKUP_DIR):
        fpath = os.path.join(BACKUP_DIR, fname)
        if os.path.isfile(fpath) and fname.endswith(".zip"):
            try:
                os.remove(fpath)
            except Exception:
                pass


def _remove_file(path: str | None) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except Exception:
            pass


async def _create_backup_zip(include_runtime_meta: bool = False) -> tuple[str, int]:
    async with _backup_lock:
        LOGGER(__name__).info("🗂️ Starting backup process for all collections…")
        await asyncio.to_thread(_prepare_backup_dir)

        collections = await mongodb.list_collection_names()

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_name = f"AnnieXMedia_Backup_{timestamp}.zip"
        zip_path = os.path.join(BACKUP_DIR, zip_name)

        non_empty_colls = 0
        with tempfile.TemporaryDirectory(dir=BACKUP_DIR, prefix="tmp_") as tmp_dir:
            for coll in collections:
                cnt = await _dump_collection(mongodb[coll], os.path.join(tmp_dir, f"{coll}.json"))
                if cnt > 0:
                    non_empty_colls += 1

            if include_runtime_meta:
                meta: Dict[str, Any] = {
                    "exported_at": datetime.utcnow().isoformat() + "Z",
                    "collections": len(collections),
                    "storage": await asyncio.to_thread(get_app_storage_breakdown),
                }
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core.self_heal import get_health_snapshot

                    meta["health"] = get_health_snapshot()
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core.track_cache import stats as tc_stats, track_cachedb

                    meta["track_cache"] = {
                        **dict(tc_stats),
                        "mongo_count": await track_cachedb.count_documents({}),
                    }
                await asyncio.to_thread(
                    _write_json,
                    os.path.join(tmp_dir, "_runtime_state", "storage_runtime_snapshot.json"),
                    meta,
                )
                err_tail = await asyncio.to_thread(_read_redacted_error_tail)
                if err_tail:
                    await asyncio.to_thread(
                        _write_json,
                        os.path.join(tmp_dir, "_runtime_state", "ignored_errors_tail.json"),
                        {"tail": err_tail},
                    )

            LOGGER(__name__).info(f"📦 Creating backup archive: {zip_name}")
            await asyncio.to_thread(_build_zip_archive, zip_path, tmp_dir)

        return zip_path, len(collections)


async def _send_backup(
    zip_path: str,
    chat_id: int,
    caption: str,
    *,
    fallback_chat_id: int | None = None,
    parse_mode: ParseMode | None = None,
) -> tuple[int, Optional[Message]]:
    try:
        try:
            sent = await app.send_document(
                chat_id=chat_id, document=zip_path, caption=caption, parse_mode=parse_mode
            )
            return chat_id, sent
        except Exception:
            if fallback_chat_id is not None and fallback_chat_id != chat_id:
                sent = await app.send_document(
                    chat_id=fallback_chat_id,
                    document=zip_path,
                    caption=caption,
                    parse_mode=parse_mode,
                )
                return fallback_chat_id, sent
            raise
    finally:
        await asyncio.to_thread(_remove_file, zip_path)


async def run_full_backup_to_group(
    reason: str = "manual",
    extra_caption: str = "",
    *,
    offload_media: bool = True,
    max_offload_files: int = 12,
    target_chat_id: int | None = None,
) -> Dict[str, Any]:
    """Offload uncached tracks + dump MongoDB & runtime state ZIP -> Telegram Group + MongoDB ledger."""
    result: Dict[str, Any] = {
        "ok": False,
        "chat_id": 0,
        "message_id": 0,
        "file_id": "",
        "zip_name": "",
        "size_bytes": 0,
        "collections": 0,
        "offloaded": {"scanned": 0, "uploaded": 0, "already_cached": 0, "skipped": 0},
        "error": "",
    }
    if not getattr(app, "id", 0) or not getattr(app, "is_connected", False):
        result["error"] = "Bot client not connected."
        return result

    dest_primary = int(target_chat_id or LOGGER_ID or OWNER_ID or 0)
    if not dest_primary:
        result["error"] = "No LOGGER_ID or OWNER_ID configured."
        return result

    if offload_media:
        with contextlib.suppress(Exception):
            from AnnieXMedia.core.track_cache import offload_downloads_to_tg_and_mongo

            result["offloaded"] = await offload_downloads_to_tg_and_mongo(max_files=max_offload_files)

    zip_path = ""
    try:
        zip_path, coll_count = await _create_backup_zip(include_runtime_meta=True)
        zip_name = os.path.basename(zip_path)
        size_bytes = await asyncio.to_thread(lambda p: os.path.getsize(p) if os.path.isfile(p) else 0, zip_path)
        off = result["offloaded"]
        caption = (
            "💾 <b>ғᴜʟʟ ᴅᴀᴛᴀʙᴀsᴇ &amp; ᴄᴀᴄʜᴇ ʙᴀᴄᴋᴜᴘ — ᴜᴘʟᴏᴀᴅᴇᴅ</b>\n\n"
            f"• <b>ʀᴇᴀsᴏɴ :</b> <code>{reason}</code>\n"
            f"• <b>ᴄᴏʟʟᴇᴄᴛɪᴏɴs ᴇxᴘᴏʀᴛᴇᴅ :</b> <code>{coll_count}</code>\n"
            f"• <b>ᴛʀᴀᴄᴋs ᴏғғʟᴏᴀᴅᴇᴅ ᴛᴏ ᴛɢ+ᴍᴏɴɢᴏ :</b> <code>{off.get('uploaded', 0)}</code> "
            f"(ᴀʟʀᴇᴀᴅʏ ᴄᴀᴄʜᴇᴅ : <code>{off.get('already_cached', 0)}</code>)\n"
            f"• <b>ᴀʀᴄʜɪᴠᴇ :</b> <code>{zip_name}</code> (<code>{size_bytes / 1024:.1f} ᴋʙ</code>)"
        )
        if extra_caption:
            caption += f"\n\n{extra_caption}"

        dest_chat, sent = await _send_backup(
            zip_path,
            dest_primary,
            caption[:1024],
            fallback_chat_id=OWNER_ID if OWNER_ID else None,
            parse_mode=ParseMode.HTML,
        )
        zip_path = ""
        doc_obj = getattr(sent, "document", None) if sent else None
        file_id = str(getattr(doc_obj, "file_id", "") or "")
        msg_id = int(getattr(sent, "id", 0) or 0)

        with contextlib.suppress(Exception):
            await storage_backupsdb.insert_one(
                {
                    "reason": str(reason)[:64],
                    "chat_id": int(dest_chat),
                    "message_id": msg_id,
                    "file_id": file_id,
                    "zip_name": zip_name,
                    "size_bytes": int(size_bytes),
                    "collections": int(coll_count),
                    "offloaded_uploaded": int(off.get("uploaded", 0)),
                    "offloaded_cached": int(off.get("already_cached", 0)),
                    "created_at": int(time.time()),
                }
            )

        result.update(
            {
                "ok": True,
                "chat_id": int(dest_chat),
                "message_id": msg_id,
                "file_id": file_id,
                "zip_name": zip_name,
                "size_bytes": int(size_bytes),
                "collections": int(coll_count),
            }
        )
        return result
    except Exception as exc:
        result["error"] = redact_secrets(str(exc))[:200]
        return result
    finally:
        if zip_path:
            await asyncio.to_thread(_remove_file, zip_path)


@app.on_message(filters.command("backup") & filters.user(OWNER_ID) & ~filters.forwarded & ~filters.via_bot)
async def manual_backup(_: Client, message: Message):
    processing = await message.reply_text(
        "🔐 <b>sᴛᴀʀᴛɪɴɢ ʙᴀᴄᴋᴜᴘ…</b>\n"
        "<i>ᴇxᴘᴏʀᴛɪɴɢ ᴍᴏɴɢᴏᴅʙ + ᴏғғʟᴏᴀᴅɪɴɢ ʟᴏᴄᴀʟ ᴍᴇᴅɪᴀ ᴄᴀᴄʜᴇs ᴛᴏ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ.</i> 🚀",
        parse_mode=ParseMode.HTML,
    )
    is_private = str(getattr(getattr(message, "chat", None), "type", "")).endswith("PRIVATE")
    pref_chat = message.chat.id if is_private or message.chat.id == LOGGER_ID else LOGGER_ID
    res = await run_full_backup_to_group(
        reason="manual_cmd",
        offload_media=True,
        target_chat_id=pref_chat,
    )
    if res["ok"]:
        if res["chat_id"] != message.chat.id:
            await processing.edit_text(
                "✅ <b>ʙᴀᴄᴋᴜᴘ ᴜᴘʟᴏᴀᴅᴇᴅ ᴛᴏ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ &amp; ʟᴏɢɢᴇᴅ ɪɴ ᴍᴏɴɢᴏᴅʙ!</b>\n"
                f"• <b>ᴄᴏʟʟᴇᴄᴛɪᴏɴs :</b> <code>{res['collections']}</code>\n"
                f"• <b>ᴍᴇᴅɪᴀ ᴏғғʟᴏᴀᴅᴇᴅ :</b> <code>{res['offloaded'].get('uploaded', 0)}</code>\n"
                f"• <b>ᴀʀᴄʜɪᴠᴇ :</b> <code>{res['zip_name']}</code>",
                parse_mode=ParseMode.HTML,
            )
        else:
            with contextlib.suppress(Exception):
                await processing.delete()
    else:
        await processing.edit_text(
            "❌ <b>ʙᴀᴄᴋᴜᴘ ғᴀɪʟᴇᴅ!</b>\n"
            f"<b>ᴇʀʀᴏʀ :</b> <code>{res['error']}</code>",
            parse_mode=ParseMode.HTML,
        )
        LOGGER(__name__).error(f"Manual backup failed: {res['error']}")


async def daily_backup_task():
    while True:
        try:
            now = datetime.now()
            target = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if now >= target:
                target += timedelta(days=1)
            await asyncio.sleep((target - now).total_seconds())
            res = await run_full_backup_to_group(reason="daily_auto", offload_media=True)
            if res["ok"]:
                LOGGER(__name__).info("Daily backup & media offload uploaded to LOGGER_ID.")
            else:
                LOGGER(__name__).error(f"Daily backup warning: {res['error']}")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            LOGGER(__name__).error(f"Daily backup failed: {redact_secrets(str(e))}")
            await asyncio.sleep(60)


_backup_task: asyncio.Task | None = None


def ensure_backup_task() -> bool:
    """Start or restart the daily backup background task if stopped."""
    global _backup_task
    if _backup_task is not None and not _backup_task.done():
        return False
    try:
        _backup_task = asyncio.get_running_loop().create_task(
            daily_backup_task(), name="daily_backup_task"
        )
        return True
    except RuntimeError:
        return False


ensure_backup_task()
