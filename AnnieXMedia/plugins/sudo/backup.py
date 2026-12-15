# Authored By Certified Coders © 2025

import asyncio
import contextlib
import html
import json
import os
import re
import tempfile
import time
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from pyrogram import Client, filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.core.dir import BACKUP_DIR, get_app_storage_breakdown
from AnnieXMedia.core.mongo import mongodb, read_mongo_storage_stats
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import redact_secrets
from config import LOGGER_ID, OWNER_ID

_backup_lock = asyncio.Lock()
_MAX_TG_ZIP_BYTES = 49 * 1024 * 1024
_MAX_ZIP_MEMBER_BYTES = 20 * 1024 * 1024
_MAX_ZIP_TOTAL_BYTES = 80 * 1024 * 1024
_COLL_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")
_PRIVATE_COLLECTIONS = frozenset({"bot_cookies", "runtime_locks"})
_MAX_BACKUP_LEDGER_DOCS = 50
storage_backupsdb = mongodb.storage_backups


async def _prune_backup_ledger(keep_latest: int = _MAX_BACKUP_LEDGER_DOCS) -> int:
    """Retain only the newest backup ledger rows so storage_backups never bloats MongoDB."""
    try:
        cnt = int(await storage_backupsdb.count_documents({}))
        if cnt <= keep_latest:
            return 0
        cursor = storage_backupsdb.find({}, projection={"_id": 1}, sort=[("created_at", -1)]).skip(keep_latest)
        old_ids = [doc["_id"] async for doc in cursor if "_id" in doc]
        if old_ids:
            res = await storage_backupsdb.delete_many({"_id": {"$in": old_ids}})
            return int(getattr(res, "deleted_count", len(old_ids)) or 0)
    except Exception:
        pass
    return 0


def _write_json(path: str, data: Any):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"), default=str)


async def _dump_collection(collection, path: str) -> int:
    data = []
    async for doc in collection.find({}):
        raw_id = doc.get("_id")
        if raw_id is not None and not isinstance(raw_id, (int, str)):
            doc.pop("_id", None)
        for key, value in list(doc.items()):
            if isinstance(value, datetime):
                doc[key] = {"__dt__": value.isoformat()}
        data.append(doc)
    if data:
        await asyncio.to_thread(_write_json, path, data)
    return len(data)


def _rehydrate_doc_dates(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Restore exported datetime markers or known ISO datetime fields back into UTC datetime objects."""
    dt_fields = ("cool_until", "last_ts", "expires_at", "trigger_at", "created_at")
    out: Dict[str, Any] = {}
    for k, v in doc.items():
        if isinstance(v, dict) and "__dt__" in v and len(v) == 1:
            try:
                parsed = datetime.fromisoformat(str(v["__dt__"]))
                out[k] = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            except Exception:
                out[k] = v["__dt__"]
        elif k in dt_fields and isinstance(v, str):
            try:
                parsed = datetime.fromisoformat(v)
                out[k] = parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            except Exception:
                out[k] = v
        else:
            out[k] = v
    return out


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

        collections = [
            c
            for c in await mongodb.list_collection_names()
            if not c.startswith("system.") and c not in _PRIVATE_COLLECTIONS
        ]

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        zip_name = f"AnnieXMedia_Backup_{timestamp}.zip"
        zip_path = os.path.join(BACKUP_DIR, zip_name)

        non_empty_colls = 0
        with tempfile.TemporaryDirectory(dir=BACKUP_DIR, prefix="tmp_") as tmp_dir:
            dump_sem = asyncio.Semaphore(4)

            async def _dump_one(cname: str) -> int:
                async with dump_sem:
                    return await _dump_collection(mongodb[cname], os.path.join(tmp_dir, f"{cname}.json"))

            counts = await asyncio.gather(*(_dump_one(c) for c in collections))
            non_empty_colls = sum(1 for c in counts if c > 0)

            if include_runtime_meta:
                meta: Dict[str, Any] = {
                    "exported_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    "collections": len(collections),
                    "non_empty_collections": non_empty_colls,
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
        "ledger_saved": False,
        "ledger_error": "",
        "offload_error": "",
        "offloaded": {"scanned": 0, "uploaded": 0, "already_cached": 0, "skipped": 0, "errors": 0},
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
        try:
            from AnnieXMedia.core.track_cache import offload_downloads_to_tg_and_mongo

            result["offloaded"] = await offload_downloads_to_tg_and_mongo(max_files=max_offload_files)
        except Exception as exc:
            err_s = redact_secrets(str(exc))[:140]
            result["offload_error"] = err_s
            LOGGER(__name__).warning(f"Media offload error during backup: {err_s}")

    zip_path = ""
    try:
        zip_path, coll_count = await _create_backup_zip(include_runtime_meta=True)
        zip_name = os.path.basename(zip_path)
        size_bytes = await asyncio.to_thread(lambda p: os.path.getsize(p) if os.path.isfile(p) else 0, zip_path)
        if size_bytes > _MAX_TG_ZIP_BYTES:
            raise RuntimeError(f"Backup archive {size_bytes / (1024 * 1024):.1f}MB exceeds Telegram 49MB Bot API upload limit.")
        off = result["offloaded"]
        caption = (
            "💾 <b>ғᴜʟʟ ᴅᴀᴛᴀʙᴀsᴇ &amp; ᴄᴀᴄʜᴇ ʙᴀᴄᴋᴜᴘ — ᴜᴘʟᴏᴀᴅᴇᴅ</b>\n\n"
            f"• <b>ʀᴇᴀsᴏɴ :</b> <code>{html.escape(str(reason))}</code>\n"
            f"• <b>ᴄᴏʟʟᴇᴄᴛɪᴏɴs ᴇxᴘᴏʀᴛᴇᴅ :</b> <code>{coll_count}</code>\n"
            f"• <b>ᴛʀᴀᴄᴋs ᴏғғʟᴏᴀᴅᴇᴅ ᴛᴏ ᴛɢ+ᴍᴏɴɢᴏ :</b> <code>{off.get('uploaded', 0)}</code> "
            f"(ᴀʟʀᴇᴀᴅʏ ᴄᴀᴄʜᴇᴅ : <code>{off.get('already_cached', 0)}</code>)\n"
            f"• <b>ᴀʀᴄʜɪᴠᴇ :</b> <code>{html.escape(zip_name)}</code> (<code>{size_bytes / 1024:.1f} ᴋʙ</code>)"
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

        try:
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
            result["ledger_saved"] = True
            await _prune_backup_ledger()
        except Exception as exc:
            err_s = redact_secrets(str(exc))[:140]
            result["ledger_error"] = err_s
            LOGGER(__name__).warning(f"MongoDB backup ledger insert failed: {err_s}")

        LOGGER(__name__).info(
            f"✅ Backup uploaded to chat {dest_chat}: {zip_name} ({coll_count} collections, {size_bytes / 1024:.1f}KB, ledger={result['ledger_saved']})"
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
        err_s = redact_secrets(str(exc))[:200]
        result["error"] = err_s
        LOGGER(__name__).error(f"Backup upload failed ({reason}): {err_s}")
        return result
    finally:
        if zip_path:
            await asyncio.to_thread(_remove_file, zip_path)


def _is_safe_zip_member(zi: zipfile.ZipInfo) -> bool:
    name = zi.filename or ""
    if not name or "\x00" in name or name.startswith(("/", "\\")) or "\\" in name:
        return False
    if ".." in name.split("/"):
        return False
    mode = (zi.external_attr >> 16) & 0o170000
    if mode == 0o120000:  # POSIX symlink
        return False
    if zi.file_size > _MAX_ZIP_MEMBER_BYTES:
        return False
    return True


def _inspect_zip_integrity(zip_path: str) -> Dict[str, Any]:
    """Validate ZIP CRC, bomb limits, safe member names, and JSON payloads."""
    info: Dict[str, Any] = {
        "ok": False,
        "collections": 0,
        "docs": 0,
        "has_runtime_meta": False,
        "bad_member": "",
        "collection_counts": {},
    }
    if not os.path.isfile(zip_path) or not zipfile.is_zipfile(zip_path):
        info["bad_member"] = "not a valid zip archive"
        return info
    total_uncompressed = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            info["bad_member"] = str(bad)
            return info
        for zi in zf.infolist():
            member = zi.filename
            if member.endswith("/"):
                continue
            if not _is_safe_zip_member(zi):
                info["bad_member"] = f"unsafe/oversized member: {member}"
                return info
            total_uncompressed += int(zi.file_size or 0)
            if total_uncompressed > _MAX_ZIP_TOTAL_BYTES:
                info["bad_member"] = "archive exceeds uncompressed safety limit"
                return info
            if not member.lower().endswith(".json"):
                continue
            rel = member[len("Annie/"):] if member.startswith("Annie/") else member
            if rel.startswith("_runtime_state/"):
                info["has_runtime_meta"] = True
                with zf.open(zi, "r") as fp:
                    json.loads(fp.read(_MAX_ZIP_MEMBER_BYTES).decode("utf-8"))
                continue
            coll_name = os.path.splitext(os.path.basename(rel))[0]
            if not _COLL_NAME_RE.match(coll_name):
                info["bad_member"] = member
                return info
            with zf.open(zi, "r") as fp:
                data = json.loads(fp.read(_MAX_ZIP_MEMBER_BYTES).decode("utf-8"))
            if not isinstance(data, list):
                info["bad_member"] = member
                return info
            info["collections"] += 1
            info["docs"] += len(data)
            info["collection_counts"][coll_name] = len(data)
    info["ok"] = True
    return info


def _load_zip_collections(zip_path: str) -> Dict[str, List[Dict[str, Any]]]:
    loaded: Dict[str, List[Dict[str, Any]]] = {}
    total_uncompressed = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        for zi in zf.infolist():
            member = zi.filename
            if member.endswith("/") or not member.lower().endswith(".json"):
                continue
            if not _is_safe_zip_member(zi):
                raise RuntimeError(f"Unsafe or oversized ZIP entry: {member}")
            total_uncompressed += int(zi.file_size or 0)
            if total_uncompressed > _MAX_ZIP_TOTAL_BYTES:
                raise RuntimeError("Backup ZIP exceeds uncompressed safety limit.")
            rel = member[len("Annie/"):] if member.startswith("Annie/") else member
            if rel.startswith("_runtime_state/") or os.path.basename(rel).startswith("system."):
                continue
            coll_name = os.path.splitext(os.path.basename(rel))[0]
            if coll_name in _PRIVATE_COLLECTIONS or not _COLL_NAME_RE.match(coll_name):
                continue
            with zf.open(zi, "r") as fp:
                data = json.loads(fp.read(_MAX_ZIP_MEMBER_BYTES).decode("utf-8"))
            if isinstance(data, list) and data:
                loaded[coll_name] = [d for d in data if isinstance(d, dict)]
    return loaded


def _natural_filter_for_doc(coll_name: str, doc: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if coll_name == "welcome" and doc.get("_id") is not None:
        return {"_id": doc["_id"]}
    if coll_name == "storage_backups" and doc.get("created_at") is not None:
        if doc.get("zip_name"):
            return {"created_at": doc["created_at"], "zip_name": doc["zip_name"]}
        return {"created_at": doc["created_at"]}
    if coll_name == "track_cache" and doc.get("vidid") and doc.get("mode"):
        return {"vidid": doc["vidid"], "mode": doc["mode"]}
    if coll_name == "game_scores" and doc.get("user_id") is not None and doc.get("game"):
        return {"user_id": doc["user_id"], "game": doc["game"]}
    if coll_name == "group_charts" and doc.get("chat_id") is not None and doc.get("vidid"):
        return {"chat_id": doc["chat_id"], "vidid": doc["vidid"]}
    if coll_name == "user_stats" and doc.get("chat_id") is not None and doc.get("user_id") is not None:
        return {"chat_id": doc["chat_id"], "user_id": doc["user_id"]}
    if coll_name == "tempadmins" and doc.get("chat_id") is not None and doc.get("user_id") is not None:
        return {"chat_id": doc["chat_id"], "user_id": doc["user_id"]}
    if coll_name == "user_quests" and doc.get("user_id") is not None and doc.get("day_key"):
        return {"user_id": doc["user_id"], "day_key": doc["day_key"]}
    if coll_name == "scheduled_parties" and doc.get("chat_id") is not None and doc.get("trigger_at") is not None:
        return {"chat_id": doc["chat_id"], "trigger_at": doc["trigger_at"]}
    if coll_name == "authuser" and doc.get("chat_id") is not None:
        return {"chat_id": doc["chat_id"]}
    for key in ("chat_id", "user_id", "sudo", "on_off", "chat_id_toggle", "_id"):
        if doc.get(key) is not None:
            return {key: doc[key]}
    return None


async def verify_backup_and_cache_pipeline(
    *,
    verify_archive: bool = True,
    replied_doc: Optional[Message] = None,
) -> Dict[str, Any]:
    """Run live diagnostics across MongoDB, Telegram LOGGER_ID group, and latest backup ZIP."""
    from AnnieXMedia.core.track_cache import get_last_cache_error, stats as tc_stats, track_cachedb

    rep: Dict[str, Any] = {
        "ok": False,
        "mongo_ok": False,
        "tg_group_ok": False,
        "tg_group_title": "",
        "archive_ok": False,
        "archive_tested": bool(verify_archive),
        "collections_verified": 0,
        "docs_verified": 0,
        "cached_tracks": 0,
        "backup_docs": 0,
        "latest_zip": "",
        "latest_at": 0,
        "mongo_stats": {},
        "errors": [],
    }

    # 1. MongoDB live ping + dbstats + collection counts
    try:
        await asyncio.wait_for(mongodb.command("ping"), timeout=5.0)
        rep["mongo_stats"] = await read_mongo_storage_stats()
        rep["cached_tracks"] = int(await track_cachedb.count_documents({}))
        rep["backup_docs"] = int(await storage_backupsdb.count_documents({}))
        latest = await storage_backupsdb.find_one({}, sort=[("created_at", -1)])
        rep["mongo_ok"] = bool(rep["mongo_stats"].get("ok", True))
    except Exception as exc:
        latest = None
        rep["errors"].append(f"ᴍᴏɴɢᴏᴅʙ : {redact_secrets(str(exc))[:120]}")

    # 2. Telegram LOGGER_ID Group connectivity & send permission
    if not getattr(app, "id", 0) or not getattr(app, "is_connected", False):
        rep["errors"].append("ᴛᴇʟᴇɢʀᴀᴍ : ʙᴏᴛ ᴄʟɪᴇɴᴛ ᴅɪsᴄᴏɴɴᴇᴄᴛᴇᴅ")
    elif not LOGGER_ID:
        rep["errors"].append("ᴛᴇʟᴇɢʀᴀᴍ : LOGGER_ID ɴᴏᴛ ᴄᴏɴғɪɢᴜʀᴇᴅ")
    else:
        try:
            chat = await asyncio.wait_for(app.get_chat(LOGGER_ID), timeout=8.0)
            rep["tg_group_title"] = str(getattr(chat, "title", None) or getattr(chat, "username", None) or LOGGER_ID)
            me_member = await asyncio.wait_for(app.get_chat_member(LOGGER_ID, "me"), timeout=8.0)
            status_str = str(getattr(me_member, "status", "")).upper()
            if "BANNED" in status_str or "KICKED" in status_str or "LEFT" in status_str:
                rep["errors"].append(f"ᴛᴇʟᴇɢʀᴀᴍ ʟᴏɢ ɢʀᴏᴜᴘ : ʙᴏᴛ sᴛᴀᴛᴜs {status_str}")
            else:
                rep["tg_group_ok"] = True
        except Exception as exc:
            rep["errors"].append(f"ᴛᴇʟᴇɢʀᴀᴍ LOGGER_ID : {redact_secrets(str(exc))[:120]}")

    if cache_err := get_last_cache_error():
        rep["errors"].append(f"ᴛɢ ᴄᴀᴄʜᴇ ʟᴀsᴛ ᴇʀʀ : {cache_err}")
    elif int(tc_stats.get("upload_errors", 0)) > 0 or int(tc_stats.get("download_errors", 0)) > 0:
        rep["errors"].append(
            f"ᴛɢ ᴄᴀᴄʜᴇ ᴇʀʀᴏʀs : ᴜᴘ={tc_stats.get('upload_errors', 0)}, ᴅʟ={tc_stats.get('download_errors', 0)}"
        )

    # 3. Verify Telegram backup ZIP download + CRC + JSON integrity
    target_file_id = ""
    if replied_doc and getattr(replied_doc, "document", None):
        target_file_id = str(replied_doc.document.file_id or "")
        rep["latest_zip"] = str(getattr(replied_doc.document, "file_name", "") or "replied.zip")
    elif isinstance(latest, dict):
        target_file_id = str(latest.get("file_id") or "")
        rep["latest_zip"] = str(latest.get("zip_name") or "")
        rep["latest_at"] = int(latest.get("created_at") or 0)

    if verify_archive:
        if not target_file_id:
            rep["errors"].append("ᴀʀᴄʜɪᴠᴇ : ɴᴏ ɢʀᴏᴜᴘ ʙᴀᴄᴋᴜᴘ ғɪʟᴇ_ɪᴅ ғᴏᴜɴᴅ ʏᴇᴛ — ʀᴜɴ /backup ғɪʀsᴛ")
        elif getattr(app, "is_connected", False):
            tmp_zip = ""
            try:
                await asyncio.to_thread(_prepare_backup_dir)
                with tempfile.TemporaryDirectory(dir=BACKUP_DIR, prefix="chk_") as tmp_dir:
                    dl_target = os.path.join(tmp_dir, "verify_backup.zip")
                    tmp_zip = await asyncio.wait_for(
                        app.download_media(target_file_id, file_name=dl_target),
                        timeout=45.0,
                    ) or ""
                    if not tmp_zip or not os.path.isfile(tmp_zip):
                        rep["errors"].append("ᴀʀᴄʜɪᴠᴇ : ᴛᴇʟᴇɢʀᴀᴍ ᴅᴏᴡɴʟᴏᴀᴅ ʀᴇᴛᴜʀɴᴇᴅ ᴇᴍᴘᴛʏ ғɪʟᴇ")
                    else:
                        zinfo = await asyncio.to_thread(_inspect_zip_integrity, tmp_zip)
                        if zinfo["ok"]:
                            rep["archive_ok"] = True
                            rep["collections_verified"] = int(zinfo["collections"])
                            rep["docs_verified"] = int(zinfo["docs"])
                        else:
                            rep["errors"].append(f"ᴀʀᴄʜɪᴠᴇ ᴄᴏʀʀᴜᴘᴛ : {zinfo['bad_member']}")
            except Exception as exc:
                rep["errors"].append(f"ᴀʀᴄʜɪᴠᴇ ᴄʜᴇᴄᴋ : {redact_secrets(str(exc))[:120]}")

    rep["ok"] = rep["mongo_ok"] and rep["tg_group_ok"] and (rep["archive_ok"] or not verify_archive) and not rep["errors"]
    return rep


@app.on_message(filters.command("backup") & filters.user(OWNER_ID) & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def manual_backup(_: Client, message: Message):
    processing = await message.reply_text(
        "🔐 <b>sᴛᴀʀᴛɪɴɢ ʙᴀᴄᴋᴜᴘ…</b>\n"
        "<i>ᴇxᴘᴏʀᴛɪɴɢ ᴍᴏɴɢᴏᴅʙ + ᴏғғʟᴏᴀᴅɪɴɢ ʟᴏᴄᴀʟ ᴍᴇᴅɪᴀ ᴄᴀᴄʜᴇs ᴛᴏ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ.</i> 🚀",
        parse_mode=ParseMode.HTML,
    )
    pref_chat = LOGGER_ID if LOGGER_ID else message.chat.id
    res = await run_full_backup_to_group(
        reason="manual_cmd",
        offload_media=True,
        target_chat_id=pref_chat,
    )
    if res["ok"]:
        off = res.get("offloaded") or {}
        ledger_lbl = "✅ ʟᴏɢɢᴇᴅ" if res.get("ledger_saved") else f"⚠️ {html.escape(str(res.get('ledger_error') or 'ɴᴏᴛ ʟᴏɢɢᴇᴅ'))}"
        if res["chat_id"] != message.chat.id:
            await processing.edit_text(
                "✅ <b>ʙᴀᴄᴋᴜᴘ ᴜᴘʟᴏᴀᴅᴇᴅ ᴛᴏ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ &amp; ᴍᴏɴɢᴏᴅʙ!</b>\n\n"
                f"• <b>ᴄᴏʟʟᴇᴄᴛɪᴏɴs :</b> <code>{res['collections']}</code>\n"
                f"• <b>ᴛʀᴀᴄᴋs ᴏғғʟᴏᴀᴅᴇᴅ :</b> <code>{off.get('uploaded', 0)}</code> (ᴀʟʀᴇᴀᴅʏ ᴄᴀᴄʜᴇᴅ : <code>{off.get('already_cached', 0)}</code>)\n"
                f"• <b>ᴀʀᴄʜɪᴠᴇ :</b> <code>{html.escape(str(res['zip_name']))}</code> (<code>{res['size_bytes'] / 1024:.1f} ᴋʙ</code>)\n"
                f"• <b>ᴍᴏɴɢᴏ ʟᴇᴅɢᴇʀ :</b> <code>{ledger_lbl}</code>",
                parse_mode=ParseMode.HTML,
            )
        else:
            with contextlib.suppress(Exception):
                await processing.delete()
    else:
        await processing.edit_text(
            "❌ <b>ʙᴀᴄᴋᴜᴘ ғᴀɪʟᴇᴅ!</b>\n"
            f"<b>ᴇʀʀᴏʀ :</b> <code>{html.escape(str(res['error']))}</code>",
            parse_mode=ParseMode.HTML,
        )
        LOGGER(__name__).error(f"Manual backup failed: {res['error']}")


@app.on_message(filters.command("restore") & filters.user(OWNER_ID) & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def cmd_restore(_: Client, message: Message):
    """Verify (`/restore check`) or apply (`/restore apply`) a Telegram Group backup ZIP."""
    arg = message.command[1].lower() if len(message.command or []) > 1 else "check"
    reply = message.reply_to_message

    if arg not in ("apply", "confirm"):
        status = await message.reply_text(
            "🧪 <b>ᴠᴇʀɪғʏɪɴɢ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ + ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ &amp; ᴄᴀᴄʜᴇ...</b>",
            parse_mode=ParseMode.HTML,
        )
        rep = await verify_backup_and_cache_pipeline(verify_archive=True, replied_doc=reply)
        ms = rep.get("mongo_stats") or {}
        err_block = (
            "\n• <b>ᴇʀʀᴏʀs :</b>\n  └ <code>" + "</code>\n  └ <code>".join(html.escape(str(e)) for e in rep["errors"]) + "</code>"
            if rep["errors"]
            else "\n• <b>ᴇʀʀᴏʀs :</b> <code>ɴᴏɴᴇ — ᴀʟʟ ᴄʜᴇᴄᴋs ᴘᴀssᴇᴅ</code>"
        )
        badge = "✅ <b>ʜᴇᴀʟᴛʜʏ</b>" if rep["ok"] else "⚠️ <b>ɪssᴜᴇs ғᴏᴜɴᴅ</b>"
        return await status.edit_text(
            f"🧪 <b>ᴛɢ + ᴍᴏɴɢᴏᴅʙ ʙᴀᴄᴋᴜᴘ &amp; ᴄᴀᴄʜᴇ ᴅɪᴀɢɴᴏsᴛɪᴄ</b> : {badge}\n\n"
            f"• <b>ᴍᴏɴɢᴏᴅʙ ᴄᴏɴɴᴇᴄᴛɪᴏɴ :</b> <code>{'✅ ᴏᴋ' if rep['mongo_ok'] else '❌ ғᴀɪʟᴇᴅ'}</code> "
            f"(<code>{ms.get('used_mb', 0.0):.2f}ᴍʙ</code> ᴜsᴇᴅ / <code>{ms.get('free_mb', 0.0):.2f}ᴍʙ</code> ғʀᴇᴇ / <code>{ms.get('quota_mb', 512.0):.0f}ᴍʙ</code>)\n"
            f"• <b>ᴛᴇʟᴇɢʀᴀᴍ ʟᴏɢ ɢʀᴏᴜᴘ :</b> <code>{'✅ ᴏᴋ' if rep['tg_group_ok'] else '❌ ᴇʀʀᴏʀ'}</code> "
            f"(<code>{html.escape(str(rep['tg_group_title'] or LOGGER_ID))}</code>)\n"
            f"• <b>ᴛɢ ᴀʀᴄʜɪᴠᴇ ʀᴇsᴛᴏʀᴇ ᴛᴇsᴛ :</b> <code>{'✅ ᴠᴇʀɪғɪᴇᴅ' if rep['archive_ok'] else '❌ ғᴀɪʟᴇᴅ'}</code> "
            f"(<code>{html.escape(str(rep['latest_zip'] or 'ɴᴏɴᴇ'))}</code>)\n"
            f"• <b>ᴠᴇʀɪғɪᴇᴅ ᴄᴏɴᴛᴇɴᴛ :</b> <code>{rep['collections_verified']}</code> ᴄᴏʟʟᴇᴄᴛɪᴏɴs, "
            f"<code>{rep['docs_verified']}</code> ᴅᴏᴄs, <code>{rep['cached_tracks']}</code> ᴄᴀᴄʜᴇᴅ ᴛʀᴀᴄᴋs"
            f"{err_block}\n\n"
            "<i>ᴛɪᴘ : ʀᴜɴ /restore apply (ᴏʀ ʀᴇᴘʟʏ ᴛᴏ ᴀ ʙᴀᴄᴋᴜᴘ .ᴢɪᴘ) ᴛᴏ ʀᴇsᴛᴏʀᴇ ᴅᴏᴄᴜᴍᴇɴᴛs ɪɴᴛᴏ ᴍᴏɴɢᴏᴅʙ.</i>",
            parse_mode=ParseMode.HTML,
        )

    replied_has_zip = bool(
        reply and getattr(reply, "document", None) and str(getattr(reply.document, "file_name", "")).lower().endswith(".zip")
    )
    target_file_id = str(reply.document.file_id) if replied_has_zip else ""
    target_name = str(reply.document.file_name) if replied_has_zip else ""
    if not target_file_id:
        latest = await storage_backupsdb.find_one({}, sort=[("created_at", -1)])
        if latest and latest.get("file_id"):
            target_file_id = str(latest["file_id"])
            target_name = str(latest.get("zip_name") or "latest_backup.zip")
    if not target_file_id:
        return await message.reply_text(
            "❌ <b>ɴᴏ ʙᴀᴄᴋᴜᴘ .ᴢɪᴘ ғᴏᴜɴᴅ.</b>\n<i>ʀᴇᴘʟʏ ᴛᴏ ᴀ ʙᴀᴄᴋᴜᴘ ᴢɪᴘ ᴏʀ ʀᴜɴ /backup ғɪʀsᴛ.</i>",
            parse_mode=ParseMode.HTML,
        )

    safe_target_name = html.escape(target_name)
    prog = await message.reply_text(
        f"♻️ <b>ʀᴇsᴛᴏʀɪɴɢ ғʀᴏᴍ <code>{safe_target_name}</code>...</b>",
        parse_mode=ParseMode.HTML,
    )
    try:
        await asyncio.to_thread(_prepare_backup_dir)
        with tempfile.TemporaryDirectory(dir=BACKUP_DIR, prefix="rst_") as tmp_dir:
            dl_path = await asyncio.wait_for(
                app.download_media(target_file_id, file_name=os.path.join(tmp_dir, "restore.zip")),
                timeout=60.0,
            )
            if not dl_path or not await asyncio.to_thread(os.path.isfile, dl_path):
                raise RuntimeError("Failed to download backup ZIP from Telegram.")
            zinfo = await asyncio.to_thread(_inspect_zip_integrity, dl_path)
            if not zinfo["ok"]:
                raise RuntimeError(f"Backup ZIP failed integrity verification: {zinfo['bad_member']}")
            colls = await asyncio.to_thread(_load_zip_collections, dl_path)

        restored_colls = 0
        restored_docs = 0
        for cname, docs in colls.items():
            coll = mongodb[cname]
            existing_cnt = await coll.count_documents({})
            keep_int_id = cname == "welcome"
            if existing_cnt == 0:
                clean_docs = []
                for d in docs:
                    item = _rehydrate_doc_dates(d)
                    if not (keep_int_id and isinstance(item.get("_id"), (int, str))):
                        item.pop("_id", None)
                    clean_docs.append(item)
                if clean_docs:
                    await coll.insert_many(clean_docs, ordered=False)
                    restored_docs += len(clean_docs)
                    restored_colls += 1
            else:
                coll_updated = 0
                try:
                    from pymongo import UpdateOne
                except ImportError:
                    UpdateOne = None
                ops = []
                single_tasks = []
                for d in docs:
                    item = _rehydrate_doc_dates(d)
                    flt = _natural_filter_for_doc(cname, item)
                    payload = {k: v for k, v in item.items() if k != "_id"}
                    if flt and payload:
                        if UpdateOne is not None:
                            ops.append(UpdateOne(flt, {"$set": payload}, upsert=True))
                        else:
                            single_tasks.append((flt, payload))
                if ops:
                    for i in range(0, len(ops), 500):
                        await coll.bulk_write(ops[i : i + 500], ordered=False)
                    coll_updated = len(ops)
                elif single_tasks:
                    rw_sem = asyncio.Semaphore(8)

                    async def _upd_one(f, p):
                        async with rw_sem:
                            await coll.update_one(f, {"$set": p}, upsert=True)

                    await asyncio.gather(*(_upd_one(f, p) for f, p in single_tasks))
                    coll_updated = len(single_tasks)
                if coll_updated:
                    restored_docs += coll_updated
                    restored_colls += 1

        from AnnieXMedia.utils.database import reset_runtime_caches_after_restore

        await reset_runtime_caches_after_restore()

        with contextlib.suppress(Exception):
            await prog.edit_text(
                "✅ <b>ᴍᴏɴɢᴏᴅʙ ʀᴇsᴛᴏʀᴇ ᴄᴏᴍᴘʟᴇᴛᴇᴅ!</b>\n\n"
                f"• <b>sᴏᴜʀᴄᴇ :</b> <code>{safe_target_name}</code>\n"
                f"• <b>ᴄᴏʟʟᴇᴄᴛɪᴏɴs ʀᴇsᴛᴏʀᴇᴅ :</b> <code>{restored_colls}</code>\n"
                f"• <b>ᴅᴏᴄᴜᴍᴇɴᴛs ᴀᴘᴘʟɪᴇᴅ :</b> <code>{restored_docs}</code>",
                parse_mode=ParseMode.HTML,
            )
    except Exception as exc:
        err_s = redact_secrets(str(exc))[:180]
        LOGGER(__name__).error(f"Restore failed: {err_s}")
        with contextlib.suppress(Exception):
            await prog.edit_text(
                f"❌ <b>ʀᴇsᴛᴏʀᴇ ғᴀɪʟᴇᴅ :</b> <code>{html.escape(err_s)}</code>",
                parse_mode=ParseMode.HTML,
            )


async def daily_backup_task():
    while True:
        try:
            now = datetime.now()
            target = now.replace(hour=0, minute=0, second=0, microsecond=0)
            if now >= target:
                target += timedelta(days=1)
            await asyncio.sleep((target - now).total_seconds())
            from AnnieXMedia.utils.database import is_autobackup

            if not await is_autobackup():
                continue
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
