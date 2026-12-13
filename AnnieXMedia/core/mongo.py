# Authored By Certified Coders © 2025
import asyncio
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorClient
from config import MONGO_DB_URI
from AnnieXMedia.core.security import redact_secrets
from ..logging import LOGGER

LOGGER(__name__).info("Connecting to your Mongo Database...")

if not MONGO_DB_URI or not str(MONGO_DB_URI).strip():
    LOGGER(__name__).error("MONGO_DB_URI is missing! Set MONGO_DB_URI in environment variables.")
    sys.exit(1)

try:
    _mongo_async_ = AsyncIOMotorClient(
        MONGO_DB_URI,
        serverSelectionTimeoutMS=12500,
        connectTimeoutMS=10000,
        maxPoolSize=20,
        minPoolSize=1,
    )
    mongodb = _mongo_async_.Annie
    LOGGER(__name__).info("Connected to your Mongo Database.")
except Exception as e:
    LOGGER(__name__).error(f"Failed to connect to your Mongo Database: {redact_secrets(str(e))}")
    sys.exit(1)


_CHAT_ID_COLLECTIONS = (
    "chats",
    "language",
    "assistants",
    "adminauth",
    "authuser",
    "playmode",
    "playtypedb",
    "skipmode",
    "upcount",
    "cplaymode",
    "blacklistChat",
    "autoend",
    "autoplaydb",
    "mode_247",
    "couple",
    "chatprefs",
)
_USER_ID_COLLECTIONS = ("tgusersdb", "gban", "blockedusers")
_EXTRA_INDEXES: Dict[str, List[List[Tuple[str, int]]]] = {
    "game_scores": [
        [("game", 1), ("score", -1), ("updated_at", 1)],
        [("user_id", 1), ("game", 1)],
    ],
    "track_cache": [
        [("vidid", 1), ("mode", 1)],
        [("updated_at", -1)],
    ],
    "user_playlists": [
        [("user_id", 1), ("updated_at", -1)],
    ],
    "vc_state": [
        [("chat_id", 1)],
        [("updated_at", -1)],
    ],
    "storage_backups": [
        [("created_at", -1)],
    ],
    "onoffper": [[("on_off", 1)]],
    "pretender": [
        [("user_id", 1)],
        [("chat_id_toggle", 1)],
    ],
    "group_charts": [
        [("chat_id", 1), ("plays", -1)],
        [("chat_id", 1), ("vidid", 1)],
        [("plays", -1)],
    ],
    "user_stats": [
        [("chat_id", 1), ("user_id", 1)],
        [("user_id", 1)],
    ],
    "arcade_profiles": [
        [("user_id", 1)],
        [("xp", -1)],
    ],
    "group_playlists": [
        [("chat_id", 1), ("updated_at", -1)],
    ],
    "scheduled_parties": [
        [("trigger_at", 1)],
        [("chat_id", 1)],
    ],
    "user_quests": [
        [("user_id", 1), ("day_key", 1)],
    ],
}


async def _ensure_single_index(coll, spec: List[Tuple[str, int]], **kw: Any) -> None:
    """Create an index idempotently without failing on legacy IndexKeySpecsConflict."""
    try:
        await coll.create_index(spec, **kw)
    except Exception as exc:
        if getattr(exc, "code", None) in (85, 86):
            retry_kw = {k: v for k, v in kw.items() if k != "sparse"}
            try:
                await coll.create_index(spec, **retry_kw)
                return
            except Exception as retry_exc:
                if getattr(retry_exc, "code", None) in (85, 86):
                    return
                raise
        raise


async def ensure_indexes() -> None:
    """Create MongoDB indexes for fast lookups and Mini App leaderboards."""
    tasks = []
    for name in _CHAT_ID_COLLECTIONS:
        tasks.append(_ensure_single_index(mongodb[name], [("chat_id", 1)], background=True))
    for name in _USER_ID_COLLECTIONS:
        tasks.append(_ensure_single_index(mongodb[name], [("user_id", 1)], background=True))
    for name, specs in _EXTRA_INDEXES.items():
        for spec in specs:
            kw = {"background": True}
            if name == "pretender":
                kw["sparse"] = True
            tasks.append(_ensure_single_index(mongodb[name], spec, **kw))

    results = await asyncio.gather(*tasks, return_exceptions=True)
    failures = [r for r in results if isinstance(r, Exception)]
    if failures:
        LOGGER(__name__).warning(
            f"MongoDB index setup completed with {len(failures)} warning(s): {redact_secrets(str(failures[0]))}"
        )
    else:
        LOGGER(__name__).info(f"MongoDB indexes verified ({len(tasks)} indexes).")


async def read_mongo_storage_stats(quota_mb: Optional[float] = None) -> Dict[str, Any]:
    """Return live MongoDB dbStats breakdown alongside configured/M0 quota."""
    env_quota = os.getenv("MONGO_QUOTA_MB")
    try:
        resolved_quota = float(env_quota) if env_quota else float(quota_mb or 512.0)
    except (TypeError, ValueError):
        resolved_quota = 512.0
    if resolved_quota <= 0:
        resolved_quota = 512.0

    try:
        raw = await asyncio.wait_for(mongodb.command("dbstats"), timeout=5.0)
        data_mb = float(raw.get("dataSize", 0) or 0) / (1024 * 1024)
        storage_mb = float(raw.get("storageSize", 0) or 0) / (1024 * 1024)
        index_mb = float(raw.get("indexSize", 0) or 0) / (1024 * 1024)
        used_mb = data_mb + index_mb
        allocated_mb = storage_mb + index_mb
        free_mb = max(0.0, resolved_quota - used_mb)
        used_pct = min(100.0, (used_mb / resolved_quota) * 100.0) if resolved_quota > 0 else 0.0
        return {
            "ok": True,
            "data_mb": round(data_mb, 2),
            "storage_mb": round(storage_mb, 2),
            "index_mb": round(index_mb, 2),
            "used_mb": round(used_mb, 2),
            "allocated_mb": round(allocated_mb, 2),
            "free_mb": round(free_mb, 2),
            "quota_mb": round(resolved_quota, 1),
            "used_pct": round(used_pct, 1),
            "collections": int(raw.get("collections", 0) or 0),
            "objects": int(raw.get("objects", 0) or 0),
            "error": "",
        }
    except Exception as exc:
        return {
            "ok": False,
            "data_mb": 0.0,
            "storage_mb": 0.0,
            "index_mb": 0.0,
            "used_mb": 0.0,
            "allocated_mb": 0.0,
            "free_mb": round(resolved_quota, 2),
            "quota_mb": round(resolved_quota, 1),
            "used_pct": 0.0,
            "collections": 0,
            "objects": 0,
            "error": redact_secrets(str(exc))[:140],
        }
