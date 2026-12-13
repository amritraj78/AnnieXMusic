# Authored By Certified Coders © 2025
import asyncio
import random
from typing import Dict, List, Optional, Union

import config
from AnnieXMedia import userbot
from AnnieXMedia.core.mongo import mongodb

def _db_heal(exc: Exception, source: str) -> None:
    try:
        from AnnieXMedia.core.self_heal import report_and_heal_error

        report_and_heal_error(exc, source=f"db:{source}")
    except Exception:
        pass

authdb = mongodb.adminauth
authuserdb = mongodb.authuser
autoenddb = mongodb.autoend
autoplaydb = mongodb.autoplaydb
mode_247db = mongodb.mode_247
assdb = mongodb.assistants
blacklist_chatdb = mongodb.blacklistChat
blockeddb = mongodb.blockedusers
chatsdb = mongodb.chats
channeldb = mongodb.cplaymode
countdb = mongodb.upcount
gbansdb = mongodb.gban
langdb = mongodb.language
onoffdb = mongodb.onoffper
playmodedb = mongodb.playmode
playtypedb = mongodb.playtypedb
skipdb = mongodb.skipmode
sudoersdb = mongodb.sudoers
usersdb = mongodb.tgusersdb
chatprefsdb = mongodb.chatprefs


active = []
activevideo = []
assistantdict = {}
autoend = {}
autoplay = {}
mode_247 = {}
count = {}
channelconnect = {}
langm = {}
loop = {}
maintenance = []
nonadmin = {}
pause = {}
playmode = {}
playtype = {}
skipmode = {}
vquality_cache = {}
fairqueue_cache = {}
requestmode_cache = {}
autolevel_cache = {}
autotrim_cache = {}
cleanmode_cache = {}
blockedwords_cache = {}
autodj_cache = {}
welcomesong_cache = {}
cleanplay_cache = {}
_authusers_cache: Dict[int, Dict[str, dict]] = {}
_banned_cache: Dict[int, bool] = {}
_gbanned_cache: Dict[int, bool] = {}
_served_users_cache: set[int] = set()
_served_chats_cache: set[int] = set()
autolyrics_cache = {}
_autoupdate_cache = None
_AUTOUPDATE_KEY = "autoupdate_flag"
_GLOBAL_AUTO_ID = "__global_auto__"
_global_auto_cache: Optional[dict] = None
_autoend_cache: Optional[bool] = None
_onoff_cache: Dict[int, bool] = {}
_maint_lock = asyncio.Lock()
mute = {}

async def get_assistant_number(chat_id: int) -> str:
    assistant = assistantdict.get(chat_id)
    return assistant


async def get_client(assistant: int):
    if int(assistant) == 1:
        return userbot.one
    elif int(assistant) == 2:
        return userbot.two
    elif int(assistant) == 3:
        return userbot.three
    elif int(assistant) == 4:
        return userbot.four
    elif int(assistant) == 5:
        return userbot.five


async def set_assistant_new(chat_id, number):
    number = int(number)
    assistantdict[chat_id] = number
    try:
        await assdb.update_one(
            {"chat_id": chat_id},
            {"$set": {"assistant": number}},
            upsert=True,
        )
    except Exception as exc:
        _db_heal(exc, "set_assistant_new")


async def set_assistant(chat_id):
    from AnnieXMedia.core.userbot import assistants

    if not assistants:
        return getattr(userbot, "one", None)
    candidates = _healthy_assistant_slots() or list(assistants)
    ran_assistant = random.choice(candidates)
    assistantdict[chat_id] = ran_assistant
    try:
        await assdb.update_one(
            {"chat_id": chat_id},
            {"$set": {"assistant": ran_assistant}},
            upsert=True,
        )
    except Exception as exc:
        _db_heal(exc, "set_assistant")
    return await get_client(ran_assistant)


async def get_assistant(chat_id: int) -> str:
    from AnnieXMedia.core.userbot import assistants

    if not assistants:
        return getattr(userbot, "one", None)

    healthy = _healthy_assistant_slots()
    valid_pool = healthy or list(assistants)
    assistant = assistantdict.get(chat_id)
    if not assistant:
        dbassistant = None
        try:
            dbassistant = await assdb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "get_assistant")
        if not isinstance(dbassistant, dict):
            return await set_assistant(chat_id)
        got_assis = dbassistant.get("assistant")
        if isinstance(got_assis, int) and not isinstance(got_assis, bool) and got_assis in list(assistants):
            from AnnieXMedia.core.self_heal import _revoked_assistants

            if got_assis not in _revoked_assistants:
                if len(assistantdict) > 2048:
                    assistantdict.clear()
                assistantdict[chat_id] = got_assis
                client_slot = got_assis if got_assis in valid_pool else (valid_pool[0] if valid_pool else got_assis)
                return await get_client(client_slot)
        return await set_assistant(chat_id)
    if assistant in valid_pool:
        return await get_client(assistant)
    if assistant in list(assistants):
        from AnnieXMedia.core.self_heal import _revoked_assistants

        if assistant not in _revoked_assistants:
            client_slot = valid_pool[0] if valid_pool else assistant
            return await get_client(client_slot)
    return await set_assistant(chat_id)


def _healthy_assistant_slots(exclude_slot: Optional[int] = None) -> list[int]:
    """Return usable assistant slot numbers, skipping revoked sessions and preferring connected ones."""
    from AnnieXMedia import userbot
    from AnnieXMedia.core.self_heal import _revoked_assistants
    from AnnieXMedia.core.userbot import assistants

    active = [idx for idx in assistants if idx not in _revoked_assistants and idx != exclude_slot]
    if not active and exclude_slot is not None:
        active = [idx for idx in assistants if idx not in _revoked_assistants]
    if not active:
        return []
    slot_map = {1: userbot.one, 2: userbot.two, 3: userbot.three, 4: userbot.four, 5: userbot.five}
    connected = [
        idx
        for idx in active
        if slot_map.get(idx) is not None and getattr(slot_map.get(idx), "is_connected", False)
    ]
    return connected or active


async def set_calls_assistant(chat_id, exclude_slot: Optional[int] = None):
    from AnnieXMedia.core.userbot import assistants

    if not assistants:
        return 1
    candidates = _healthy_assistant_slots(exclude_slot=exclude_slot) or [
        idx for idx in assistants if idx != exclude_slot
    ] or list(assistants)
    ran_assistant = random.choice(candidates)
    assistantdict[chat_id] = ran_assistant
    try:
        await assdb.update_one(
            {"chat_id": chat_id},
            {"$set": {"assistant": ran_assistant}},
            upsert=True,
        )
    except Exception as exc:
        _db_heal(exc, "set_calls_assistant")
    return ran_assistant


async def group_assistant(self, chat_id: int) -> int:
    from AnnieXMedia.core.userbot import assistants

    healthy = _healthy_assistant_slots()
    valid_pool = healthy or list(assistants)
    assistant = assistantdict.get(chat_id)
    if not assistant:
        dbassistant = None
        try:
            dbassistant = await assdb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "group_assistant")
        got = dbassistant.get("assistant") if isinstance(dbassistant, dict) else None
        if isinstance(got, int) and not isinstance(got, bool) and got in list(assistants):
            from AnnieXMedia.core.self_heal import _revoked_assistants

            if got not in _revoked_assistants:
                if len(assistantdict) > 2048:
                    assistantdict.clear()
                assistantdict[chat_id] = got
                assis = got if got in valid_pool else (valid_pool[0] if valid_pool else got)
            else:
                assis = await set_calls_assistant(chat_id)
        else:
            assis = await set_calls_assistant(chat_id)
    else:
        if assistant in valid_pool:
            assis = assistant
        elif assistant in list(assistants):
            from AnnieXMedia.core.self_heal import _revoked_assistants

            if assistant not in _revoked_assistants:
                assis = valid_pool[0] if valid_pool else assistant
            else:
                assis = await set_calls_assistant(chat_id)
        else:
            assis = await set_calls_assistant(chat_id)
    slot_map = {
        1: getattr(self, "one", None),
        2: getattr(self, "two", None),
        3: getattr(self, "three", None),
        4: getattr(self, "four", None),
        5: getattr(self, "five", None),
    }
    chosen = slot_map.get(int(assis) if isinstance(assis, int) and not isinstance(assis, bool) else 1)
    if chosen is not None:
        return chosen
    for fallback in slot_map.values():
        if fallback is not None:
            return fallback
    return slot_map[1]


async def is_skipmode(chat_id: int) -> bool:
    mode = skipmode.get(chat_id)
    if mode is None:
        try:
            user = await skipdb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "is_skipmode")
            return True
        if not user:
            skipmode[chat_id] = True
            return True
        skipmode[chat_id] = False
        return False
    return bool(mode)


async def skip_on(chat_id: int):
    skipmode[chat_id] = True
    try:
        return await skipdb.delete_many({"chat_id": chat_id})
    except Exception as exc:
        _db_heal(exc, "skip_on")


async def skip_off(chat_id: int):
    skipmode[chat_id] = False
    try:
        return await skipdb.update_one(
            {"chat_id": chat_id}, {"$set": {"chat_id": chat_id}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "skip_off")


async def get_upvote_count(chat_id: int) -> int:
    if chat_id not in count:
        try:
            doc = await countdb.find_one({"chat_id": chat_id})
            val = int(doc["mode"]) if isinstance(doc, dict) and doc.get("mode") is not None else 5
        except Exception as exc:
            _db_heal(exc, "get_upvote_count")
            return 5
        if len(count) > 2048:
            count.clear()
        count[chat_id] = val
        return val
    return count[chat_id]


async def set_upvotes(chat_id: int, mode: int):
    count[chat_id] = mode
    try:
        await countdb.update_one(
            {"chat_id": chat_id}, {"$set": {"mode": mode}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "set_upvotes")


async def is_autoend() -> bool:
    """Return True if automatic idle empty-VC termination is enabled (defaults ON)."""
    global _autoend_cache
    if _autoend_cache is not None:
        return bool(_autoend_cache)
    try:
        doc = await autoenddb.find_one({"chat_id": 1234})
        val = True if doc is None else bool(doc.get("enabled", True))
        _autoend_cache = val
    except Exception as exc:
        _db_heal(exc, "is_autoend")
        return True
    return bool(_autoend_cache)


async def autoend_on():
    global _autoend_cache
    _autoend_cache = True
    try:
        await autoenddb.update_one(
            {"chat_id": 1234}, {"$set": {"chat_id": 1234, "enabled": True}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "autoend_on")


async def autoend_off():
    global _autoend_cache
    _autoend_cache = False
    try:
        await autoenddb.update_one(
            {"chat_id": 1234}, {"$set": {"chat_id": 1234, "enabled": False}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "autoend_off")


async def is_autoupdate() -> bool:
    """Return True if idle self-update automation is enabled."""
    global _autoupdate_cache
    if _autoupdate_cache is not None:
        return bool(_autoupdate_cache)
    try:
        doc = await autoenddb.find_one({"chat_id": _AUTOUPDATE_KEY})
    except Exception as exc:
        _db_heal(exc, "is_autoupdate")
        return bool(getattr(config, "AUTO_UPDATE", False))
    if doc is None:
        val = bool(getattr(config, "AUTO_UPDATE", False))
    else:
        val = bool(doc.get("enabled", False))
    _autoupdate_cache = val
    return val


async def autoupdate_on() -> None:
    global _autoupdate_cache
    _autoupdate_cache = True
    try:
        await autoenddb.update_one(
            {"chat_id": _AUTOUPDATE_KEY}, {"$set": {"enabled": True}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "autoupdate_on")


async def autoupdate_off() -> None:
    global _autoupdate_cache
    _autoupdate_cache = False
    try:
        await autoenddb.update_one(
            {"chat_id": _AUTOUPDATE_KEY}, {"$set": {"enabled": False}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "autoupdate_off")


_AUTO_CHAT_KEYS = (
    "autoplay",
    "autolevel",
    "autotrim",
    "clean_mode",
    "clean_player",
    "welcome_song",
    "autodj",
    "autolyrics",
)

_AUTO_SYS_KEYS = (
    "autoleave",
    "autoprefetch",
    "autocache",
    "autoheal",
    "autostorage",
    "autobackup",
    "autoadmin",
    "autowelcome",
    "autoimposter",
)

_ALL_GLOBAL_AUTO_KEYS = _AUTO_CHAT_KEYS + _AUTO_SYS_KEYS

_AUTO_CACHE_MAP = {
    "autolevel": autolevel_cache,
    "autotrim": autotrim_cache,
    "clean_mode": cleanmode_cache,
    "clean_player": cleanplay_cache,
    "welcome_song": welcomesong_cache,
    "autodj": autodj_cache,
    "autolyrics": autolyrics_cache,
}


def _global_auto_defaults() -> dict[str, bool]:
    defaults = {k: True for k in _ALL_GLOBAL_AUTO_KEYS}
    defaults["autoplay"] = bool(getattr(config, "AUTOPLAY_DEFAULT", True))
    defaults["autoleave"] = bool(getattr(config, "AUTO_LEAVING_ASSISTANT", True))
    defaults["autoimposter"] = True
    return defaults


async def get_global_auto_prefs() -> dict[str, bool]:
    """Return global default states for all automatic music, group & system engines."""
    global _global_auto_cache
    defaults = _global_auto_defaults()
    if isinstance(_global_auto_cache, dict):
        return {k: bool(_global_auto_cache.get(k, defaults[k])) for k in _ALL_GLOBAL_AUTO_KEYS}
    try:
        doc = await chatprefsdb.find_one({"chat_id": _GLOBAL_AUTO_ID})
    except Exception as exc:
        _db_heal(exc, "get_global_auto_prefs")
        return defaults
    merged = {
        k: bool(doc.get(k, defaults[k])) if isinstance(doc, dict) else defaults[k]
        for k in _ALL_GLOBAL_AUTO_KEYS
    }
    _global_auto_cache = dict(merged)
    return merged


def _sync_call_playback_cache(chat_id: Optional[int] = None, *, field: Optional[str] = None, value=None) -> None:
    """Keep StreamController playback caches synchronized when audio/video prefs change."""
    try:
        from AnnieXMedia.core import call as call_mod
    except Exception:
        return
    if chat_id is None:
        if field in ("autolevel", "autotrim"):
            call_mod.chat_audio_flags.clear()
        elif field == "vquality":
            call_mod.chat_video_quality.clear()
        elif field is None:
            call_mod.chat_audio_flags.clear()
            call_mod.chat_video_quality.clear()
        return
    if field == "autolevel":
        cur = call_mod.chat_audio_flags.get(chat_id)
        if isinstance(cur, dict) and value is not None:
            cur["autolevel"] = bool(value)
        else:
            call_mod.chat_audio_flags.pop(chat_id, None)
    elif field == "autotrim":
        cur = call_mod.chat_audio_flags.get(chat_id)
        if isinstance(cur, dict) and value is not None:
            cur["trim"] = bool(value)
        else:
            call_mod.chat_audio_flags.pop(chat_id, None)
    elif field == "vquality":
        if value is not None:
            call_mod.chat_video_quality[chat_id] = str(value)
        else:
            call_mod.chat_video_quality.pop(chat_id, None)
    else:
        call_mod.chat_audio_flags.pop(chat_id, None)
        call_mod.chat_video_quality.pop(chat_id, None)


async def set_global_auto_pref(field: str, enabled: bool) -> bool:
    """Update a global auto-feature default and sync existing group caches & docs."""
    global _global_auto_cache
    val = bool(enabled)
    cur = await get_global_auto_prefs()
    cur[field] = val
    _global_auto_cache = dict(cur)
    try:
        await chatprefsdb.update_one(
            {"chat_id": _GLOBAL_AUTO_ID}, {"$set": {field: val}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, f"set_global_{field}")
    if field == "autoplay":
        autoplay.clear()
        try:
            await autoplaydb.update_many({}, {"$set": {"enabled": val}})
        except Exception as exc:
            _db_heal(exc, "sync_global_autoplay")
    elif field in _AUTO_CACHE_MAP:
        _AUTO_CACHE_MAP[field].clear()
        if field in ("autolevel", "autotrim"):
            _sync_call_playback_cache(None, field=field)
        try:
            await chatprefsdb.update_many(
                {"chat_id": {"$ne": _GLOBAL_AUTO_ID}}, {"$set": {field: val}}
            )
        except Exception as exc:
            _db_heal(exc, f"sync_global_{field}")
    elif field == "autowelcome":
        try:
            from AnnieXMedia.mongo.welcomedb import set_all_welcome_state

            await set_all_welcome_state(val)
        except Exception as exc:
            _db_heal(exc, "sync_global_autowelcome")
    elif field == "autoimposter":
        try:
            from AnnieXMedia.mongo.pretenderdb import set_all_imposter_state

            await set_all_imposter_state(val)
        except Exception as exc:
            _db_heal(exc, "sync_global_autoimposter")
    return val


async def set_all_global_auto(enabled: bool) -> dict[str, bool]:
    """Enable or disable ALL automatic features & background engines globally."""
    global _global_auto_cache
    val = bool(enabled)
    state = {k: val for k in _ALL_GLOBAL_AUTO_KEYS}
    _global_auto_cache = dict(state)
    fields = {k: val for k in _AUTO_CACHE_MAP}
    autoplay.clear()
    for cache in _AUTO_CACHE_MAP.values():
        cache.clear()
    _sync_call_playback_cache(None)
    await asyncio.gather(
        autoend_on() if val else autoend_off(),
        autoupdate_on() if val else autoupdate_off(),
        add_on(2) if val else add_off(2),
    )
    try:
        from AnnieXMedia.mongo.welcomedb import set_all_welcome_state
        from AnnieXMedia.mongo.pretenderdb import set_all_imposter_state

        await asyncio.gather(
            chatprefsdb.update_one({"chat_id": _GLOBAL_AUTO_ID}, {"$set": state}, upsert=True),
            chatprefsdb.update_many({"chat_id": {"$ne": _GLOBAL_AUTO_ID}}, {"$set": fields}),
            autoplaydb.update_many({}, {"$set": {"enabled": val}}),
            set_all_welcome_state(val),
            set_all_imposter_state(val),
        )
    except Exception as exc:
        _db_heal(exc, "set_all_global_auto")
    return state


async def _get_global_sys_flag(field: str, default: bool = True) -> bool:
    prefs = await get_global_auto_prefs()
    return bool(prefs.get(field, default))


async def is_autoleave() -> bool:
    return await _get_global_sys_flag("autoleave", True)


async def set_autoleave(enabled: bool) -> bool:
    return await set_global_auto_pref("autoleave", enabled)


async def is_autoprefetch() -> bool:
    return await _get_global_sys_flag("autoprefetch", True)


async def set_autoprefetch(enabled: bool) -> bool:
    return await set_global_auto_pref("autoprefetch", enabled)


async def is_autocache() -> bool:
    return await _get_global_sys_flag("autocache", True)


async def set_autocache(enabled: bool) -> bool:
    return await set_global_auto_pref("autocache", enabled)


async def is_autoheal() -> bool:
    return await _get_global_sys_flag("autoheal", True)


async def set_autoheal(enabled: bool) -> bool:
    return await set_global_auto_pref("autoheal", enabled)


async def is_autostorage() -> bool:
    return await _get_global_sys_flag("autostorage", True)


async def set_autostorage(enabled: bool) -> bool:
    return await set_global_auto_pref("autostorage", enabled)


async def is_autobackup() -> bool:
    return await _get_global_sys_flag("autobackup", True)


async def set_autobackup(enabled: bool) -> bool:
    return await set_global_auto_pref("autobackup", enabled)


async def is_autoadmin_sync() -> bool:
    return await _get_global_sys_flag("autoadmin", True)


async def set_autoadmin_sync(enabled: bool) -> bool:
    return await set_global_auto_pref("autoadmin", enabled)


async def is_autowelcome_default() -> bool:
    return await _get_global_sys_flag("autowelcome", True)


async def set_autowelcome_default(enabled: bool) -> bool:
    return await set_global_auto_pref("autowelcome", enabled)


async def is_autoimposter_default() -> bool:
    return await _get_global_sys_flag("autoimposter", True)


async def set_autoimposter_default(enabled: bool) -> bool:
    return await set_global_auto_pref("autoimposter", enabled)


async def is_autoplay(chat_id: int) -> bool:
    """Return True if smart radio autoplay is enabled for the group."""
    mode = autoplay.get(chat_id)
    if mode is None:
        try:
            doc = await autoplaydb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "is_autoplay")
            return bool(getattr(config, "AUTOPLAY_DEFAULT", True))
        if doc is None:
            gprefs = await get_global_auto_prefs()
            default_val = bool(gprefs.get("autoplay", bool(getattr(config, "AUTOPLAY_DEFAULT", True))))
            autoplay[chat_id] = default_val
            return default_val
        enabled = bool(doc.get("enabled", True))
        autoplay[chat_id] = enabled
        return enabled
    return bool(mode)


async def autoplay_on(chat_id: int):
    autoplay[chat_id] = True
    try:
        await autoplaydb.update_one(
            {"chat_id": chat_id}, {"$set": {"enabled": True}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "autoplay_on")


async def autoplay_off(chat_id: int):
    autoplay[chat_id] = False
    try:
        await autoplaydb.update_one(
            {"chat_id": chat_id}, {"$set": {"enabled": False}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "autoplay_off")


async def is_247(chat_id: int) -> bool:
    """Return True if 24/7 mode is enabled for the group."""
    cached = mode_247.get(chat_id)
    if cached is not None:
        return bool(cached)
    try:
        doc = await mode_247db.find_one({"chat_id": chat_id})
    except Exception as exc:
        _db_heal(exc, "is_247")
        return False
    enabled = bool(doc.get("enabled", False)) if doc else False
    mode_247[chat_id] = enabled
    return enabled


async def enable_247(chat_id: int) -> None:
    mode_247[chat_id] = True
    try:
        await mode_247db.update_one(
            {"chat_id": chat_id}, {"$set": {"enabled": True}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "enable_247")


async def disable_247(chat_id: int) -> None:
    mode_247[chat_id] = False
    try:
        await mode_247db.update_one(
            {"chat_id": chat_id}, {"$set": {"enabled": False}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "disable_247")


async def get_247_count() -> int:
    try:
        return await mode_247db.count_documents({"enabled": True})
    except Exception:
        return sum(1 for v in mode_247.values() if v)


async def _get_chat_pref(chat_id: int, cache: dict, field: str, default):
    if chat_id in cache:
        return cache[chat_id]
    try:
        doc = await chatprefsdb.find_one({"chat_id": chat_id})
    except Exception as exc:
        _db_heal(exc, f"get_{field}")
        return default
    if isinstance(doc, dict) and field in doc and doc.get(field) is not None:
        val = doc.get(field)
    elif field in _AUTO_CHAT_KEYS:
        gprefs = await get_global_auto_prefs()
        val = gprefs.get(field, default)
    else:
        val = default
    if val is None:
        val = default
    if len(cache) > 2048:
        cache.clear()
    cache[chat_id] = val
    return val


async def _set_chat_pref(chat_id: int, cache: dict, field: str, value) -> None:
    if len(cache) > 2048:
        cache.clear()
    cache[chat_id] = value
    try:
        await chatprefsdb.update_one(
            {"chat_id": chat_id}, {"$set": {field: value}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, f"set_{field}")
    if field in ("autolevel", "autotrim", "vquality"):
        _sync_call_playback_cache(chat_id, field=field, value=value)


async def get_video_quality(chat_id: int) -> str:
    """Return configured per-chat VC video quality: 'auto', '480p', or '720p'."""
    val = str(await _get_chat_pref(chat_id, vquality_cache, "vquality", "auto")).lower()
    return val if val in ("auto", "480p", "720p") else "auto"


async def set_video_quality(chat_id: int, mode: str) -> str:
    clean = str(mode or "auto").strip().lower()
    if clean not in ("auto", "480p", "720p"):
        clean = "auto"
    await _set_chat_pref(chat_id, vquality_cache, "vquality", clean)
    return clean


async def get_fairqueue_limit(chat_id: int) -> int:
    """Return max upcoming queued tracks per non-admin user (0 = disabled)."""
    try:
        val = int(await _get_chat_pref(chat_id, fairqueue_cache, "fairqueue_limit", 0))
    except (TypeError, ValueError):
        val = 0
    return max(0, min(10, val))


async def set_fairqueue_limit(chat_id: int, limit: int) -> int:
    try:
        val = max(0, min(10, int(limit)))
    except (TypeError, ValueError):
        val = 0
    await _set_chat_pref(chat_id, fairqueue_cache, "fairqueue_limit", val)
    return val


async def is_request_mode(chat_id: int) -> bool:
    """Return True if non-admin song requests require admin approval in chat."""
    return bool(await _get_chat_pref(chat_id, requestmode_cache, "request_mode", False))


async def set_request_mode(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, requestmode_cache, "request_mode", val)
    return val


async def is_autolevel(chat_id: int) -> bool:
    """Return True if dynamic audio loudness normalization (dynaudnorm) is enabled."""
    return bool(await _get_chat_pref(chat_id, autolevel_cache, "autolevel", True))


async def set_autolevel(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, autolevel_cache, "autolevel", val)
    return val


async def is_autotrim(chat_id: int) -> bool:
    """Return True if leading silence trimming (silenceremove) is enabled."""
    return bool(await _get_chat_pref(chat_id, autotrim_cache, "autotrim", True))


async def set_autotrim(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, autotrim_cache, "autotrim", val)
    return val


async def is_clean_mode(chat_id: int) -> bool:
    """Return True if clean content/spam track filter is enabled."""
    return bool(await _get_chat_pref(chat_id, cleanmode_cache, "clean_mode", True))


async def set_clean_mode(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, cleanmode_cache, "clean_mode", val)
    return val


async def get_blocked_words(chat_id: int) -> list[str]:
    raw = await _get_chat_pref(chat_id, blockedwords_cache, "blocked_words", [])
    if not isinstance(raw, list):
        return []
    return [str(w).strip().lower() for w in raw if str(w).strip()][:25]


async def set_blocked_words(chat_id: int, words: list[str]) -> list[str]:
    clean = list(dict.fromkeys(str(w).strip().lower()[:40] for w in words if str(w).strip()))[:25]
    await _set_chat_pref(chat_id, blockedwords_cache, "blocked_words", clean)
    return clean


async def is_autodj(chat_id: int) -> bool:
    """Return True if AI DJ voice intro transitions are enabled."""
    return bool(await _get_chat_pref(chat_id, autodj_cache, "autodj", True))


async def set_autodj(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, autodj_cache, "autodj", val)
    return val


async def is_welcome_song(chat_id: int) -> bool:
    """Return True if member join VC welcome audio shoutout is enabled."""
    return bool(await _get_chat_pref(chat_id, welcomesong_cache, "welcome_song", True))


async def set_welcome_song(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, welcomesong_cache, "welcome_song", val)
    return val


async def is_clean_player(chat_id: int) -> bool:
    """Return True if old Now Playing cards are automatically cleaned when tracks change."""
    return bool(await _get_chat_pref(chat_id, cleanplay_cache, "clean_player", True))


async def set_clean_player(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, cleanplay_cache, "clean_player", val)
    return val


async def is_autolyrics(chat_id: int) -> bool:
    """Return True if synced live lyrics ticker starts automatically on VC songs."""
    return bool(await _get_chat_pref(chat_id, autolyrics_cache, "autolyrics", True))


async def set_autolyrics(chat_id: int, enabled: bool) -> bool:
    val = bool(enabled)
    await _set_chat_pref(chat_id, autolyrics_cache, "autolyrics", val)
    return val


async def set_all_chat_auto(chat_id: int, enabled: bool) -> dict[str, bool]:
    """Enable or disable all per-chat automatic features in one atomic update."""
    val = bool(enabled)
    fields = {
        "autolevel": val,
        "autotrim": val,
        "clean_mode": val,
        "clean_player": val,
        "welcome_song": val,
        "autodj": val,
        "autolyrics": val,
    }
    if val:
        await autoplay_on(chat_id)
    else:
        await autoplay_off(chat_id)
    for cache, key in (
        (autolevel_cache, "autolevel"),
        (autotrim_cache, "autotrim"),
        (cleanmode_cache, "clean_mode"),
        (cleanplay_cache, "clean_player"),
        (welcomesong_cache, "welcome_song"),
        (autodj_cache, "autodj"),
        (autolyrics_cache, "autolyrics"),
    ):
        if len(cache) > 2048:
            cache.clear()
        cache[chat_id] = val
    try:
        from AnnieXMedia.mongo.welcomedb import set_state
        from AnnieXMedia.mongo.pretenderdb import impo_on, impo_off

        await asyncio.gather(
            chatprefsdb.update_one({"chat_id": chat_id}, {"$set": fields}, upsert=True),
            set_state(chat_id, "on" if val else "off"),
            impo_on(chat_id) if val else impo_off(chat_id),
        )
    except Exception as exc:
        _db_heal(exc, "set_all_chat_auto")
    _sync_call_playback_cache(chat_id, field="autolevel", value=val)
    _sync_call_playback_cache(chat_id, field="autotrim", value=val)
    if not val:
        try:
            from AnnieXMedia.plugins.tools.livecaption import stop_live_caption

            stop_live_caption(chat_id)
        except Exception:
            pass
    return {"autoplay": val, **fields, "autowelcome": val, "autoimposter": val}


async def enable_all_existing_chats_auto() -> int:
    """Flip all automatic defaults ON across all existing chat preference documents."""
    global _global_auto_cache
    fields = {
        "autolevel": True,
        "autotrim": True,
        "clean_mode": True,
        "clean_player": True,
        "welcome_song": True,
        "autodj": True,
        "autolyrics": True,
        "vquality": "auto",
    }
    _global_auto_cache = {k: True for k in _ALL_GLOBAL_AUTO_KEYS}
    for cache in (
        autoplay,
        autolevel_cache,
        autotrim_cache,
        cleanmode_cache,
        cleanplay_cache,
        welcomesong_cache,
        autodj_cache,
        autolyrics_cache,
    ):
        for k in list(cache.keys()):
            cache[k] = True
    vquality_cache.clear()
    _sync_call_playback_cache(None)
    await asyncio.gather(autoend_on(), autoupdate_on(), add_on(2))
    modified = 0
    try:
        from AnnieXMedia.mongo.welcomedb import set_all_welcome_state
        from AnnieXMedia.mongo.pretenderdb import set_all_imposter_state

        _, res1, res2, _, _ = await asyncio.gather(
            chatprefsdb.update_one(
                {"chat_id": _GLOBAL_AUTO_ID},
                {"$set": {k: True for k in _ALL_GLOBAL_AUTO_KEYS}},
                upsert=True,
            ),
            chatprefsdb.update_many({"chat_id": {"$ne": _GLOBAL_AUTO_ID}}, {"$set": fields}),
            autoplaydb.update_many({}, {"$set": {"enabled": True}}),
            set_all_welcome_state(True),
            set_all_imposter_state(True),
        )
        modified += int(getattr(res1, "matched_count", 0) or getattr(res1, "modified_count", 0) or 0)
        modified += int(getattr(res2, "matched_count", 0) or getattr(res2, "modified_count", 0) or 0)
    except Exception as exc:
        _db_heal(exc, "enable_all_existing_chats_auto")
    return modified


async def get_loop(chat_id: int) -> int:
    lop = loop.get(chat_id)
    if not lop:
        return 0
    return lop


async def set_loop(chat_id: int, mode: int):
    loop[chat_id] = mode


async def get_cmode(chat_id: int) -> int:
    if chat_id not in channelconnect:
        try:
            doc = await channeldb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "get_cmode")
            return None
        val = doc.get("mode") if isinstance(doc, dict) else None
        channelconnect[chat_id] = val
        return val
    return channelconnect[chat_id]


async def set_cmode(chat_id: int, mode: int):
    channelconnect[chat_id] = mode
    try:
        await channeldb.update_one(
            {"chat_id": chat_id}, {"$set": {"mode": mode}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "set_cmode")


async def get_playtype(chat_id: int) -> str:
    mode = playtype.get(chat_id)
    if not mode:
        try:
            doc = await playtypedb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "get_playtype")
            return "Everyone"
        if not isinstance(doc, dict) or not doc.get("mode"):
            playtype[chat_id] = "Everyone"
            return "Everyone"
        playtype[chat_id] = doc["mode"]
        return doc["mode"]
    return mode


async def set_playtype(chat_id: int, mode: str):
    playtype[chat_id] = mode
    try:
        await playtypedb.update_one(
            {"chat_id": chat_id}, {"$set": {"mode": mode}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "set_playtype")


async def get_playmode(chat_id: int) -> str:
    mode = playmode.get(chat_id)
    if not mode:
        try:
            doc = await playmodedb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "get_playmode")
            return "Direct"
        if not isinstance(doc, dict) or not doc.get("mode"):
            playmode[chat_id] = "Direct"
            return "Direct"
        playmode[chat_id] = doc["mode"]
        return doc["mode"]
    return mode


async def set_playmode(chat_id: int, mode: str):
    playmode[chat_id] = mode
    try:
        await playmodedb.update_one(
            {"chat_id": chat_id}, {"$set": {"mode": mode}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "set_playmode")


async def get_lang(chat_id: int) -> str:
    mode = langm.get(chat_id)
    if not mode:
        try:
            lang = await langdb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "get_lang")
            return "en"
        if not isinstance(lang, dict) or not lang.get("lang"):
            langm[chat_id] = "en"
            return "en"
        langm[chat_id] = lang["lang"]
        return lang["lang"]
    return mode


async def set_lang(chat_id: int, lang: str):
    langm[chat_id] = lang
    try:
        await langdb.update_one({"chat_id": chat_id}, {"$set": {"lang": lang}}, upsert=True)
    except Exception as exc:
        _db_heal(exc, "set_lang")


async def is_music_playing(chat_id: int) -> bool:
    mode = pause.get(chat_id)
    if not mode:
        return False
    return mode


async def music_on(chat_id: int):
    pause[chat_id] = True


async def music_off(chat_id: int):
    pause[chat_id] = False

async def is_muted(chat_id: int) -> bool:
    mode = mute.get(chat_id)
    if not mode:
        return False
    return mode


async def get_active_chats() -> list:
    return list(active)


async def is_active_chat(chat_id: int) -> bool:
    if chat_id not in active:
        return False
    else:
        return True


async def add_active_chat(chat_id: int):
    if chat_id not in active:
        active.append(chat_id)


async def remove_active_chat(chat_id: int):
    if chat_id in active:
        active.remove(chat_id)


async def get_active_video_chats() -> list:
    return list(activevideo)


async def is_active_video_chat(chat_id: int) -> bool:
    if chat_id not in activevideo:
        return False
    else:
        return True


async def add_active_video_chat(chat_id: int):
    if chat_id not in activevideo:
        activevideo.append(chat_id)


async def remove_active_video_chat(chat_id: int):
    if chat_id in activevideo:
        activevideo.remove(chat_id)


async def check_nonadmin_chat(chat_id: int) -> bool:
    return await is_nonadmin_chat(chat_id)


async def is_nonadmin_chat(chat_id: int) -> bool:
    mode = nonadmin.get(chat_id)
    if mode is None:
        try:
            user = await authdb.find_one({"chat_id": chat_id})
        except Exception as exc:
            _db_heal(exc, "is_nonadmin_chat")
            return False
        if not user:
            nonadmin[chat_id] = False
            return False
        nonadmin[chat_id] = True
        return True
    return bool(mode)


async def add_nonadmin_chat(chat_id: int):
    nonadmin[chat_id] = True
    try:
        return await authdb.update_one(
            {"chat_id": chat_id}, {"$set": {"chat_id": chat_id}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "add_nonadmin_chat")


async def remove_nonadmin_chat(chat_id: int):
    nonadmin[chat_id] = False
    try:
        return await authdb.delete_many({"chat_id": chat_id})
    except Exception as exc:
        _db_heal(exc, "remove_nonadmin_chat")


async def is_on_off(on_off: int) -> bool:
    if on_off in _onoff_cache:
        return _onoff_cache[on_off]
    try:
        onoff = await onoffdb.find_one({"on_off": on_off})
        val = bool(onoff)
        _onoff_cache[on_off] = val
        return val
    except Exception as exc:
        _db_heal(exc, "is_on_off")
        return False


async def add_on(on_off: int):
    _onoff_cache[on_off] = True
    try:
        return await onoffdb.update_one(
            {"on_off": on_off}, {"$set": {"on_off": on_off}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "add_on")


async def add_off(on_off: int):
    _onoff_cache[on_off] = False
    try:
        return await onoffdb.delete_many({"on_off": on_off})
    except Exception as exc:
        _db_heal(exc, "add_off")


_MAINT_KEY = "maintenance"


async def is_maintenance():
    if not maintenance:
        async with _maint_lock:
            if not maintenance:
                try:
                    get = await onoffdb.find_one({"on_off": _MAINT_KEY})
                except Exception as exc:
                    _db_heal(exc, "is_maintenance")
                    return True
                maintenance.clear()
                maintenance.append(1 if get else 2)
    return 1 not in maintenance


async def maintenance_off():
    async with _maint_lock:
        maintenance.clear()
        maintenance.append(2)
        try:
            return await onoffdb.delete_many({"on_off": _MAINT_KEY})
        except Exception as exc:
            _db_heal(exc, "maintenance_off")


async def maintenance_on():
    async with _maint_lock:
        maintenance.clear()
        maintenance.append(1)
        try:
            return await onoffdb.update_one(
                {"on_off": _MAINT_KEY}, {"$set": {"on_off": _MAINT_KEY}}, upsert=True
            )
        except Exception as exc:
            _db_heal(exc, "maintenance_on")


async def is_served_user(user_id: int) -> bool:
    if user_id in _served_users_cache:
        return True
    try:
        user = await usersdb.find_one({"user_id": user_id})
        if user:
            if len(_served_users_cache) < 8192:
                _served_users_cache.add(user_id)
            return True
        return False
    except Exception as exc:
        _db_heal(exc, "is_served_user")
        return False


async def get_served_users() -> list:
    users_list = []
    try:
        async for user in usersdb.find({"user_id": {"$gt": 0}}):
            users_list.append(user)
    except Exception as exc:
        _db_heal(exc, "get_served_users")
    return users_list


async def get_served_users_count() -> int:
    try:
        return await usersdb.count_documents({"user_id": {"$gt": 0}})
    except Exception as exc:
        _db_heal(exc, "get_served_users_count")
        return 0


async def add_served_user(user_id: int):
    if user_id in _served_users_cache:
        return None
    try:
        res = await usersdb.update_one(
            {"user_id": user_id}, {"$set": {"user_id": user_id}}, upsert=True
        )
        if len(_served_users_cache) < 8192:
            _served_users_cache.add(user_id)
        return res
    except Exception as exc:
        _db_heal(exc, "add_served_user")


async def get_served_chats() -> list:
    chats_list = []
    try:
        async for chat in chatsdb.find({"chat_id": {"$lt": 0}}):
            chats_list.append(chat)
    except Exception as exc:
        _db_heal(exc, "get_served_chats")
    return chats_list


async def get_served_chats_count() -> int:
    try:
        return await chatsdb.count_documents({"chat_id": {"$lt": 0}})
    except Exception as exc:
        _db_heal(exc, "get_served_chats_count")
        return 0


async def is_served_chat(chat_id: int) -> bool:
    if chat_id in _served_chats_cache:
        return True
    try:
        chat = await chatsdb.find_one({"chat_id": chat_id})
        if chat:
            if len(_served_chats_cache) < 4096:
                _served_chats_cache.add(chat_id)
            return True
        return False
    except Exception as exc:
        _db_heal(exc, "is_served_chat")
        return False


async def add_served_chat(chat_id: int):
    if chat_id in _served_chats_cache:
        return None
    try:
        res = await chatsdb.update_one(
            {"chat_id": chat_id}, {"$set": {"chat_id": chat_id}}, upsert=True
        )
        if len(_served_chats_cache) < 4096:
            _served_chats_cache.add(chat_id)
        return res
    except Exception as exc:
        _db_heal(exc, "add_served_chat")


async def remove_served_chat(chat_id: int):
    _served_chats_cache.discard(chat_id)
    try:
        await chatsdb.delete_many({"chat_id": chat_id})
    except Exception as exc:
        _db_heal(exc, "remove_served_chat")


async def blacklisted_chats() -> list:
    chats_list = []
    try:
        async for chat in blacklist_chatdb.find({"chat_id": {"$lt": 0}}):
            if chat.get("chat_id") is not None:
                chats_list.append(chat["chat_id"])
    except Exception as exc:
        _db_heal(exc, "blacklisted_chats")
    return chats_list


async def blacklist_chat(chat_id: int) -> bool:
    try:
        res = await blacklist_chatdb.update_one(
            {"chat_id": chat_id}, {"$set": {"chat_id": chat_id}}, upsert=True
        )
        return bool(res.upserted_id)
    except Exception as exc:
        _db_heal(exc, "blacklist_chat")
        return False


async def whitelist_chat(chat_id: int) -> bool:
    try:
        res = await blacklist_chatdb.delete_many({"chat_id": chat_id})
        return res.deleted_count > 0
    except Exception as exc:
        _db_heal(exc, "whitelist_chat")
        return False


async def _get_authusers(chat_id: int) -> Dict[str, dict]:
    cached = _authusers_cache.get(chat_id)
    if cached is not None:
        return cached
    try:
        _notes = await authuserdb.find_one({"chat_id": chat_id})
    except Exception as exc:
        _db_heal(exc, "_get_authusers")
        return {}
    notes = _notes.get("notes") or {} if isinstance(_notes, dict) else {}
    if len(_authusers_cache) > 2048:
        _authusers_cache.clear()
    _authusers_cache[chat_id] = notes
    return notes


async def get_authuser_names(chat_id: int) -> List[str]:
    notes = await _get_authusers(chat_id)
    return list(notes.keys())


async def get_authuser(chat_id: int, name: str) -> Union[bool, dict]:
    _notes = await _get_authusers(chat_id)
    safe_name = str(name).replace(".", "")
    return _notes.get(safe_name, False)


async def save_authuser(chat_id: int, name: str, note: dict):
    safe_name = str(name).replace(".", "")
    _authusers_cache.pop(chat_id, None)
    try:
        await authuserdb.update_one(
            {"chat_id": chat_id}, {"$set": {f"notes.{safe_name}": note}}, upsert=True
        )
    except Exception as exc:
        _db_heal(exc, "save_authuser")


async def delete_authuser(chat_id: int, name: str) -> bool:
    safe_name = str(name).replace(".", "")
    _authusers_cache.pop(chat_id, None)
    try:
        res = await authuserdb.update_one(
            {"chat_id": chat_id, f"notes.{safe_name}": {"$exists": True}},
            {"$unset": {f"notes.{safe_name}": ""}},
        )
        return res.modified_count > 0
    except Exception as exc:
        _db_heal(exc, "delete_authuser")
        return False


async def get_gbanned() -> list:
    results = []
    try:
        async for user in gbansdb.find({"user_id": {"$gt": 0}}):
            if user.get("user_id") is not None:
                results.append(user["user_id"])
    except Exception as exc:
        _db_heal(exc, "get_gbanned")
    return results


async def is_gbanned_user(user_id: int) -> bool:
    cached = _gbanned_cache.get(user_id)
    if cached is not None:
        return cached
    try:
        user = await gbansdb.find_one({"user_id": user_id})
        val = bool(user)
        if len(_gbanned_cache) > 4096:
            _gbanned_cache.clear()
        _gbanned_cache[user_id] = val
        return val
    except Exception as exc:
        _db_heal(exc, "is_gbanned_user")
        return False


async def add_gban_user(user_id: int) -> bool:
    _gbanned_cache[user_id] = True
    try:
        await gbansdb.update_one(
            {"user_id": user_id}, {"$set": {"user_id": user_id}}, upsert=True
        )
        return True
    except Exception as exc:
        _db_heal(exc, "add_gban_user")
        return False


async def remove_gban_user(user_id: int) -> bool:
    _gbanned_cache[user_id] = False
    try:
        await gbansdb.delete_many({"user_id": user_id})
        return True
    except Exception as exc:
        _db_heal(exc, "remove_gban_user")
        return False


async def get_sudoers() -> list:
    try:
        sudoers = await sudoersdb.find_one({"sudo": "sudo"})
    except Exception as exc:
        _db_heal(exc, "get_sudoers")
        return []
    if not sudoers:
        return []
    return list(sudoers.get("sudoers") or [])


async def add_sudo(user_id: int) -> bool:
    try:
        await sudoersdb.update_one(
            {"sudo": "sudo"}, {"$addToSet": {"sudoers": int(user_id)}}, upsert=True
        )
        return True
    except Exception as exc:
        _db_heal(exc, "add_sudo")
        return False


async def remove_sudo(user_id: int) -> bool:
    try:
        await sudoersdb.update_one(
            {"sudo": "sudo"}, {"$pull": {"sudoers": int(user_id)}}
        )
        return True
    except Exception as exc:
        _db_heal(exc, "remove_sudo")
        return False


async def get_banned_users() -> list:
    results = []
    try:
        async for user in blockeddb.find({"user_id": {"$gt": 0}}):
            user_id = user.get("user_id")
            if user_id is not None:
                results.append(user_id)
    except Exception as exc:
        _db_heal(exc, "get_banned_users")
    return results


async def get_banned_count() -> int:
    try:
        return await blockeddb.count_documents({"user_id": {"$gt": 0}})
    except Exception as exc:
        _db_heal(exc, "get_banned_count")
        return 0


async def is_banned_user(user_id: int) -> bool:
    cached = _banned_cache.get(user_id)
    if cached is not None:
        return cached
    try:
        user = await blockeddb.find_one({"user_id": user_id})
        val = bool(user)
        if len(_banned_cache) > 4096:
            _banned_cache.clear()
        _banned_cache[user_id] = val
        return val
    except Exception as exc:
        _db_heal(exc, "is_banned_user")
        return False


async def add_banned_user(user_id: int) -> bool:
    _banned_cache[user_id] = True
    try:
        await blockeddb.update_one(
            {"user_id": user_id}, {"$set": {"user_id": user_id}}, upsert=True
        )
        return True
    except Exception as exc:
        _db_heal(exc, "add_banned_user")
        return False


async def remove_banned_user(user_id: int) -> bool:
    _banned_cache[user_id] = False
    try:
        await blockeddb.delete_many({"user_id": user_id})
        return True
    except Exception as exc:
        _db_heal(exc, "remove_banned_user")
        return False


async def reset_runtime_caches_after_restore() -> None:
    """Clear all in-memory DB/playback caches and reload SUDOERS + BANNED_USERS after DB restore."""
    global _global_auto_cache, _autoend_cache, _autoupdate_cache
    _global_auto_cache = None
    _autoend_cache = None
    _autoupdate_cache = None
    _onoff_cache.clear()
    maintenance.clear()
    _authusers_cache.clear()
    _banned_cache.clear()
    _gbanned_cache.clear()
    _served_users_cache.clear()
    _served_chats_cache.clear()
    for cache in (
        assistantdict,
        autoplay,
        mode_247,
        count,
        channelconnect,
        langm,
        loop,
        nonadmin,
        pause,
        playmode,
        playtype,
        skipmode,
        vquality_cache,
        fairqueue_cache,
        requestmode_cache,
        autolevel_cache,
        autotrim_cache,
        cleanmode_cache,
        blockedwords_cache,
        autodj_cache,
        welcomesong_cache,
        cleanplay_cache,
        autolyrics_cache,
    ):
        cache.clear()
    _sync_call_playback_cache(None)
    try:
        from AnnieXMedia.mongo.pretenderdb import clear_pretender_cache

        clear_pretender_cache(None)
    except Exception:
        pass
    try:
        from AnnieXMedia.misc import SUDOERS
        from config import BANNED_USERS, OWNER_ID

        sudoers, g_ids, b_ids = await asyncio.gather(
            get_sudoers(),
            get_gbanned(),
            get_banned_users(),
        )
        SUDOERS.clear()
        SUDOERS.add(OWNER_ID)
        for uid in sudoers:
            SUDOERS.add(int(uid))
        BANNED_USERS.clear()
        for uid in list(g_ids) + list(b_ids):
            BANNED_USERS.add(int(uid))
    except Exception as exc:
        _db_heal(exc, "reset_runtime_caches_after_restore")
