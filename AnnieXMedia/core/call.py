# Authored By Certified Coders © 2025
import asyncio
import contextlib
import hashlib
import html
import os
import re
import time
import uuid
from datetime import datetime, timedelta
from typing import Optional, Union

from ntgcalls import TelegramServerError, ConnectionNotFound
from pyrogram import Client
from pyrogram.enums import ParseMode
from pyrogram.errors import FloodWait, ChatAdminRequired
from pyrogram.types import InlineKeyboardMarkup, LinkPreviewOptions
from pytgcalls import PyTgCalls
import pytgcalls.exceptions as _pt_exc
from pytgcalls.exceptions import NoActiveGroupCall, NoAudioSourceFound, NoVideoSourceFound
from pytgcalls.types import AudioQuality, ChatUpdate, MediaStream, StreamEnded, Update, VideoQuality

import config
from strings import get_string
from AnnieXMedia import LOGGER, YouTube, app
from AnnieXMedia.misc import db
from AnnieXMedia.utils.database import (
    add_active_chat,
    add_active_video_chat,
    get_lang,
    get_loop,
    get_video_quality,
    group_assistant,
    is_247,
    is_autoend,
    is_autolevel,
    is_autoplay,
    is_autotrim,
    is_music_playing,
    music_off,
    music_on,
    mute,
    remove_active_chat,
    remove_active_video_chat,
    set_autolevel,
    set_autotrim,
    set_calls_assistant,
    set_loop,
    set_video_quality,
)
from AnnieXMedia.utils.tuning import LOW_RESOURCE_HOST
from AnnieXMedia.core.prefetch import (
    queue_smart_autoplay_track,
    record_played_track,
    schedule_prefetch_next,
)
from AnnieXMedia.core.security import is_safe_http_url, redact_secrets, sanitize_telegram_user_html
from AnnieXMedia.core.tasks import spawn_task
from AnnieXMedia.core.track_cache import is_valid_vidid
from AnnieXMedia.core.vc_state import (
    clear_sleep_timer,
    clear_vc_snapshot,
    schedule_snapshot_save,
)
from AnnieXMedia.utils.exceptions import AssistantErr
from AnnieXMedia.utils.formatters import check_duration, seconds_to_min, speed_converter
from AnnieXMedia.utils.inline.play import stream_markup
from AnnieXMedia.utils.stream.autoclear import auto_clean
from AnnieXMedia.utils.thumbnails import get_thumb
from AnnieXMedia.utils.errors import capture_internal_err

autoend = {}


def _pt_exc_tuple(*names: str) -> tuple[type[BaseException], ...]:
    classes = []
    for name in names:
        cls = getattr(_pt_exc, name, None)
        if isinstance(cls, type) and issubclass(cls, BaseException):
            classes.append(cls)
    return tuple(classes)


_UNMUTE_ERRORS = _pt_exc_tuple("UnMuteNeeded")
_RECOVERABLE_JOIN_ERRORS = (
    asyncio.TimeoutError,
    TimeoutError,
    ConnectionError,
    ConnectionNotFound,
    TelegramServerError,
    *_pt_exc_tuple(
        "TimedOutAnswer",
        "AlreadyJoinedError",
        "UnMuteNeeded",
        "GroupCallNotFoundError",
        "NotConnectedError",
    ),
)


def _format_call_error(exc: BaseException) -> str:
    msg = redact_secrets(str(exc)).strip()
    name = type(exc).__name__
    if not msg:
        return name
    return msg if msg.startswith(name) else f"{name}: {msg}"


AUDIO_FX_FILTERS = {
    "normal": "",
    "bass": "equalizer=f=60:t=q:w=1:g=7,equalizer=f=120:t=q:w=1.2:g=5,acompressor=threshold=-12dB:ratio=3",
    "8d": "apulsator=hz=0.125",
    "lofi": "lowpass=f=3400,aecho=0.8:0.75:35:0.25",
    "vocal": "highpass=f=120,equalizer=f=2800:t=q:w=1.2:g=5,acompressor=threshold=-14dB:ratio=2.5",
    "karaoke": "pan=stereo|c0=c0-c1|c1=c1-c0",
    "concert": "aecho=0.8:0.88:60:0.4,equalizer=f=90:t=q:w=1:g=4,equalizer=f=12000:t=q:w=1:g=3",
    "chipmunk": "asetrate=44100*1.35,aresample=44100,atempo=0.92",
    "vaporwave": "asetrate=44100*0.75,aresample=44100,lowpass=f=3200",
    "slowed": "asetrate=44100*0.85,aresample=44100,aecho=0.8:0.88:55:0.35",
    "nightcore": "asetrate=44100*1.18,aresample=44100",
}
chat_audio_fx: dict[int, dict[str, Union[str, int, float]]] = {}
chat_audio_flags: dict[int, dict[str, bool]] = {}
chat_video_quality: dict[int, str] = {}


def get_effective_video_quality(chat_id: Optional[int] = None) -> VideoQuality:
    """Return adaptive or chat-configured VideoQuality (defaults to SD_480p on low-CPU hosts)."""
    sd_480 = getattr(VideoQuality, "SD_480p", VideoQuality.HD_720p)
    mode = chat_video_quality.get(chat_id, "auto") if chat_id is not None else "auto"
    if mode == "720p":
        return VideoQuality.HD_720p
    if mode == "480p":
        return sd_480
    return sd_480 if LOW_RESOURCE_HOST else VideoQuality.HD_720p


async def sync_chat_video_quality(chat_id: int, orig_chat_id: Optional[int] = None) -> str:
    """Load persisted video quality preference into fast lookup cache (cplay-aware)."""
    mode = await get_video_quality(chat_id)
    if mode == "auto" and orig_chat_id and orig_chat_id != chat_id:
        mode = await get_video_quality(orig_chat_id)
    if len(chat_video_quality) > 2048:
        chat_video_quality.clear()
    chat_video_quality[chat_id] = mode
    return mode


_TIME_STR_RE = re.compile(r"^\d{1,3}(?::\d{2}){1,3}$")


async def sync_chat_audio_flags(chat_id: int, orig_chat_id: Optional[int] = None) -> dict[str, bool]:
    """Load persisted autolevel (dynaudnorm) and autotrim flags for FFmpeg filter chain."""
    al, tr = await asyncio.gather(is_autolevel(chat_id), is_autotrim(chat_id))
    if orig_chat_id and orig_chat_id != chat_id:
        al2, tr2 = await asyncio.gather(is_autolevel(orig_chat_id), is_autotrim(orig_chat_id))
        al = al and al2
        tr = tr and tr2
    if len(chat_audio_flags) > 2048:
        chat_audio_flags.clear()
    flags = {"autolevel": bool(al), "trim": bool(tr)}
    chat_audio_flags[chat_id] = flags
    return flags


def get_track_elapsed_seconds(track: Optional[dict], *, is_playing: bool = True) -> int:
    """Return accurate elapsed seconds for active track, falling back to wall-clock delta."""
    if not isinstance(track, dict):
        return 0
    dur = max(0, int(track.get("seconds") or 0))
    played = max(0, int(track.get("played") or 0))
    if played == 0 and is_playing:
        started_at = float(track.get("played_started_at") or 0.0)
        if started_at > 0:
            spd = max(0.5, min(2.0, float(track.get("speed") or 1.0)))
            played = max(0, int((time.time() - started_at) * spd))
    return min(played, dur) if dur > 0 else played


def get_audio_settings(chat_id: int) -> dict[str, Union[str, int, float]]:
    cfg = chat_audio_fx.get(chat_id)
    if not isinstance(cfg, dict):
        return {"fx": "normal", "volume": 100, "speed": 1.0}
    fx = str(cfg.get("fx") or "normal")
    if fx not in AUDIO_FX_FILTERS:
        fx = "normal"
    try:
        vol = max(10, min(200, int(cfg.get("volume") or 100)))
    except (TypeError, ValueError):
        vol = 100
    try:
        spd = round(max(0.5, min(2.0, float(cfg.get("speed") or 1.0))), 2)
    except (TypeError, ValueError):
        spd = 1.0
    return {"fx": fx, "volume": vol, "speed": spd}


def build_ffmpeg_params(chat_id: int, base_params: str = None) -> Optional[str]:
    cfg = get_audio_settings(chat_id)
    flags = chat_audio_flags.get(chat_id) or {}
    af_parts = []
    if flags.get("trim"):
        af_parts.append("silenceremove=start_periods=1:start_threshold=-45dB:detection=peak")
    fx_chain = AUDIO_FX_FILTERS.get(str(cfg["fx"]), "")
    if fx_chain:
        af_parts.append(fx_chain)
    if flags.get("autolevel"):
        af_parts.append("dynaudnorm=f=150:g=15")
    spd = float(cfg.get("speed") or 1.0)
    if abs(spd - 1.0) >= 0.01:
        af_parts.append(f"atempo={spd:.2f}")
    vol = int(cfg["volume"])
    if vol != 100:
        af_parts.append(f"volume={vol / 100:.2f}")

    parts = []
    if base_params and str(base_params).strip():
        parts.append(str(base_params).strip())
    if af_parts:
        parts.append(f"-filter:a {','.join(af_parts)}")
    return " ".join(parts) if parts else None


def dynamic_media_stream(
    path: str,
    video: bool = False,
    ffmpeg_params: str = None,
    chat_id: int = None,
) -> MediaStream:
    final_params = build_ffmpeg_params(chat_id, ffmpeg_params) if chat_id is not None else ffmpeg_params
    if video:
        return MediaStream(
            media_path=path,
            audio_parameters=AudioQuality.HIGH,
            video_parameters=get_effective_video_quality(chat_id),
            audio_flags=MediaStream.Flags.REQUIRED,
            video_flags=MediaStream.Flags.REQUIRED,
            ffmpeg_parameters=final_params,
        )
    else:
        return MediaStream(
            media_path=path,
            audio_parameters=AudioQuality.HIGH,
            audio_flags=MediaStream.Flags.REQUIRED,
            video_flags=MediaStream.Flags.IGNORE,
            ffmpeg_parameters=final_params,
        )


def _format_card_caption(base_caption: str, track: Optional[dict]) -> str:
    ded = str((track or {}).get("dedication") or "").strip() if isinstance(track, dict) else ""
    if not ded:
        return base_caption
    return f"{base_caption}\n\n💝 <b>ᴅᴇᴅɪᴄᴀᴛᴇᴅ :</b> {ded}"


async def send_now_playing_card(
    target_chat_id: int,
    track: dict,
    _,
    *,
    markup: Optional[InlineKeyboardMarkup] = None,
    bot_username: Optional[str] = None,
    reply_msg=None,
    short_title: bool = True,
):
    """Send standardized Now Playing card across VC transitions, skips, and Mini App."""
    if not isinstance(track, dict):
        return None
    bot_user = bot_username or getattr(app, "username", None) or config.BOT_USERNAME
    raw_title = "❓ Mystery Song Roulette" if track.get("mystery") else str(track.get("title") or "Unknown").title()
    safe_title = html.escape(raw_title[:23] if short_title else raw_title[:60])
    user = sanitize_telegram_user_html(track.get("by"))
    queued = str(track.get("file") or "")
    videoid = str(track.get("vidid") or "")
    streamtype = str(track.get("streamtype") or "audio")
    dur = str(track.get("dur") or "0:00")
    chat_key = int(track.get("_vc_chat_id") or target_chat_id)
    if markup is None:
        markup = InlineKeyboardMarkup(stream_markup(_, chat_key))

    if "index_" in queued:
        photo = config.STREAM_IMG_URL
        caption = _format_card_caption(_["stream_2"].format(user), track)
        card_kind = "tg"
    elif videoid == "telegram":
        photo = config.TELEGRAM_AUDIO_URL if streamtype == "audio" else config.TELEGRAM_VIDEO_URL
        caption = _format_card_caption(_["stream_1"].format(config.SUPPORT_CHAT, safe_title, dur, user), track)
        card_kind = "tg"
    elif videoid == "soundcloud":
        photo = config.SOUNCLOUD_IMG_URL if streamtype == "audio" else config.TELEGRAM_VIDEO_URL
        caption = _format_card_caption(_["stream_1"].format(config.SUPPORT_CHAT, safe_title, dur, user), track)
        card_kind = "tg"
    else:
        photo = await get_thumb(
            videoid,
            meta={"title": raw_title, "duration": dur, "thumb": track.get("thumb")},
        )
        caption = _format_card_caption(
            _["stream_1"].format(f"https://t.me/{bot_user}?start=info_{videoid}", safe_title, dur, user),
            track,
        )
        card_kind = "tg" if "live_" in queued else "stream"

    run = None
    send_photo_fn = (
        lambda: reply_msg.reply_photo(photo=photo, caption=caption, parse_mode=ParseMode.HTML, reply_markup=markup)
    ) if reply_msg else (
        lambda: app.send_photo(chat_id=target_chat_id, photo=photo, caption=caption, parse_mode=ParseMode.HTML, reply_markup=markup)
    )
    send_text_fn = (
        lambda: reply_msg.reply_text(caption, parse_mode=ParseMode.HTML, reply_markup=markup)
    ) if reply_msg else (
        lambda: app.send_message(chat_id=target_chat_id, text=caption, parse_mode=ParseMode.HTML, reply_markup=markup)
    )
    try:
        run = await send_photo_fn()
    except FloodWait as fw:
        wait_s = min(int(getattr(fw, "value", 1) or 1), 5)
        await asyncio.sleep(wait_s)
        try:
            run = await send_photo_fn()
        except Exception:
            with contextlib.suppress(Exception):
                run = await send_text_fn()
    except Exception:
        with contextlib.suppress(Exception):
            run = await send_text_fn()

    if run is not None:
        track["mystic"] = run
        track["markup"] = card_kind
        with contextlib.suppress(Exception):
            from AnnieXMedia.core.party_sync import register_and_clean_previous_card

            spawn_task(register_and_clean_previous_card(target_chat_id, run), name=f"clean_np_{target_chat_id}")
        with contextlib.suppress(Exception):
            from AnnieXMedia.plugins.tools.livecaption import start_auto_live_caption_if_enabled

            spawn_task(
                start_auto_live_caption_if_enabled(target_chat_id, chat_key, track),
                name=f"autolrc_{chat_key}",
            )
    return run


async def resolve_track_source(
    track: dict,
    *,
    is_video: bool = False,
    mystic=None,
    prefer_download: bool = True,
) -> tuple[Optional[str], bool, bool]:
    """Resolve playable path/URL for queued entry. Returns (source, direct, is_live)."""
    if not isinstance(track, dict):
        return None, False, False
    queued = str(track.get("file") or "")
    vidid = str(track.get("vidid") or "")
    title = str(track.get("title") or "")

    if "live_" in queued:
        n, link = await YouTube.video(vidid, True)
        return (link if n and link else None), True, True

    if "vid_" in queued:
        if prefer_download:
            with contextlib.suppress(Exception):
                file_path, direct = await YouTube.download(
                    vidid, mystic, videoid=True, video=is_video, title=title
                )
                if file_path:
                    return file_path, bool(direct), False
            n, link = await YouTube.video(vidid, True)
            if n and link:
                return link, False, False
            return None, False, False
        n, link = await YouTube.video(vidid, True)
        if n and link:
            return link, False, False
        file_path, direct = await YouTube.download(
            vidid, mystic, videoid=True, video=is_video, title=title
        )
        return file_path, bool(direct), False

    if "index_" in queued:
        return vidid, False, False

    if not queued.startswith(("http://", "https://")) and not os.path.exists(queued) and is_valid_vidid(vidid):
        from AnnieXMedia.core.track_cache import resolve_missing_local_file

        queued = await resolve_missing_local_file(track, queued)
    return (queued or None), False, False

async def _clear_(chat_id: int) -> None:
    popped = db.pop(chat_id, None)
    if popped:
        await auto_clean(popped)
    db[chat_id] = []
    autoend.pop(chat_id, None)
    mute.pop(chat_id, None)
    chat_audio_fx.pop(chat_id, None)
    chat_audio_flags.pop(chat_id, None)
    chat_video_quality.pop(chat_id, None)
    clear_sleep_timer(chat_id)
    with contextlib.suppress(Exception):
        from AnnieXMedia.core.reactions import clear_chat_reactions

        clear_chat_reactions(chat_id)
    with contextlib.suppress(Exception):
        from AnnieXMedia.plugins.tools.livecaption import stop_live_caption

        stop_live_caption(chat_id)
    await music_off(chat_id)
    await remove_active_video_chat(chat_id)
    await remove_active_chat(chat_id)
    await set_loop(chat_id, 0)
    try:
        spawn_task(clear_vc_snapshot(chat_id), name=f"vc_clear_{chat_id}")
    except RuntimeError:
        pass

class Call:
    """Manage assistant Pyrogram clients and PyTgCalls voice/video call sessions."""

    _CLIENT_SLOTS = (
        ("AnnieXAssis1", "userbot1", "one", "STRING1"),
        ("AnnieXAssis2", "userbot2", "two", "STRING2"),
        ("AnnieXAssis3", "userbot3", "three", "STRING3"),
        ("AnnieXAssis4", "userbot4", "four", "STRING4"),
        ("AnnieXAssis5", "userbot5", "five", "STRING5"),
    )

    def __init__(self):
        for _, ub_attr, call_attr, _ in self._CLIENT_SLOTS:
            setattr(self, ub_attr, None)
            setattr(self, call_attr, None)
        self._clients_built = False
        self.active_calls: set[int] = set()
        self._locks: dict[int, asyncio.Lock] = {}
        self._bg_tasks: set[asyncio.Task] = set()
        self._last_transition_ts: dict[int, float] = {}
        self._fail_streaks: dict[int, int] = {}

    def _bot_username(self) -> str:
        return getattr(app, "username", None) or config.BOT_USERNAME

    def _mark_transition(self, chat_id: int) -> None:
        if len(self._last_transition_ts) > 2048:
            self._last_transition_ts.pop(next(iter(self._last_transition_ts)), None)
        self._last_transition_ts[chat_id] = time.monotonic()
        with contextlib.suppress(Exception):
            from AnnieXMedia.plugins.admins.callback import voter

            voter.pop(chat_id, None)
            config.confirmer.pop(chat_id, None)
        with contextlib.suppress(Exception):
            from AnnieXMedia.plugins.admins.voteskip import clear_voteskip

            clear_voteskip(chat_id)

    def _ensure_clients(self) -> None:
        if self._clients_built:
            return
        from AnnieXMedia import userbot

        for session_name, ub_attr, call_attr, cfg_attr in self._CLIENT_SLOTS:
            # Share the primary userbot Client (with no_updates=False) so PyTgCalls
            # receives MTProto group-call signaling updates and avoids dual logins.
            ub = getattr(userbot, call_attr, None)
            if ub is not None and getattr(ub, "no_updates", False):
                ub.no_updates = False
            if ub is None:
                raw_session = (getattr(config, cfg_attr, None) or "").strip()
                if raw_session and raw_session.lower() != "none":
                    ub = Client(
                        session_name,
                        config.API_ID,
                        config.API_HASH,
                        session_string=raw_session,
                        no_updates=False,
                        workers=2,
                        max_concurrent_transmissions=1,
                        max_message_cache_size=40,
                        max_topic_cache_size=16,
                        max_sticker_set_name_cache_size=16,
                        fetch_stories=False,
                        fetch_stickers=False,
                    )
                    setattr(userbot, call_attr, ub)
            setattr(self, ub_attr, ub)
            setattr(self, call_attr, PyTgCalls(ub, workers=2) if ub is not None else None)
        self._clients_built = True

    def _assistant_ub(self, assistant) -> Optional[Client]:
        if assistant is None:
            return None
        for _, ub_attr, call_attr, _ in self._CLIENT_SLOTS:
            if getattr(self, call_attr, None) is assistant:
                return getattr(self, ub_attr, None)
        return getattr(assistant, "mtproto_client", None)

    async def _prepare_ub_for_call(self, ub: Optional[Client], chat_id: int) -> None:
        if ub is None:
            return
        try:
            if not getattr(ub, "is_initialized", True):
                await asyncio.wait_for(ub.start(), timeout=15.0)
            elif not getattr(ub, "is_connected", True):
                await asyncio.wait_for(ub.connect(), timeout=12.0)
        except Exception as exc:
            LOGGER(__name__).warning(
                f"Assistant reconnect check skipped for {chat_id}: {_format_call_error(exc)[:160]}"
            )
        with contextlib.suppress(Exception):
            await asyncio.wait_for(ub.resolve_peer(chat_id), timeout=8.0)

    async def _play_stream_with_recovery(
        self,
        assistant,
        chat_id: int,
        stream: MediaStream,
    ) -> None:
        ub = self._assistant_ub(assistant)
        await self._prepare_ub_for_call(ub, chat_id)

        try:
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            return
        except NoActiveGroupCall:
            # Voice chat might have just started moments ago; re-resolve peer and retry once.
            await asyncio.sleep(0.9)
            await self._prepare_ub_for_call(ub, chat_id)
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            return
        except FloodWait as fw:
            wait_s = int(getattr(fw, "value", 0) or 0)
            if wait_s > 8:
                raise
            await asyncio.sleep(max(wait_s, 1) + 0.5)
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            return
        except _RECOVERABLE_JOIN_ERRORS as first_exc:
            LOGGER(__name__).warning(
                f"Retrying group call join in {chat_id} after {_format_call_error(first_exc)[:180]}"
            )
            if _UNMUTE_ERRORS and isinstance(first_exc, _UNMUTE_ERRORS):
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(assistant.unmute(chat_id), timeout=5.0)
            with contextlib.suppress(Exception):
                await asyncio.wait_for(assistant.leave_call(chat_id), timeout=5.0)
            await asyncio.sleep(1.0)
            await self._prepare_ub_for_call(ub, chat_id)
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)

    def _lock_for(self, chat_id: int) -> asyncio.Lock:
        lock = self._locks.get(chat_id)
        if lock is None:
            if len(self._locks) > 2048:
                for k in list(self._locks.keys()):
                    if not self._locks[k].locked() and k not in self.active_calls:
                        self._locks.pop(k, None)
            lock = asyncio.Lock()
            self._locks[chat_id] = lock
        return lock

    async def _abort_failed_track(self, client, chat_id: int, pop_front: bool = True) -> None:
        if len(self._fail_streaks) > 2048:
            self._fail_streaks.pop(next(iter(self._fail_streaks)), None)
        streak = self._fail_streaks.get(chat_id, 0) + 1
        self._fail_streaks[chat_id] = streak

        check = db.get(chat_id)
        if await get_loop(chat_id) > 0:
            await set_loop(chat_id, 0)
        autoplay_on = await is_autoplay(chat_id)

        async def _stop_aborted_call() -> None:
            self._fail_streaks.pop(chat_id, None)
            await _clear_(chat_id)
            autoend.pop(chat_id, None)
            if chat_id in self.active_calls:
                if client is not None:
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(client.leave_call(chat_id), timeout=5.0)
                self.active_calls.discard(chat_id)

        # Prevent infinite Autoplay/retry error loops if VC or downloader fails repeatedly
        if client is None or streak >= 2:
            if check and pop_front:
                popped = check.pop(0)
                await auto_clean(popped)
            await _stop_aborted_call()
            return

        if not pop_front:
            if not check and not autoplay_on:
                await _stop_aborted_call()
                return
            spawn_task(self.play(client, chat_id), name=f"retry_play_{chat_id}")
            return

        # Only pop directly when stopping completely (1 item left and autoplay disabled);
        # otherwise let self.play() pop the failed front track once to avoid double-skipping.
        if not check or (len(check) <= 1 and not autoplay_on):
            if check:
                popped = check.pop(0)
                await auto_clean(popped)
            await _stop_aborted_call()
            return
        spawn_task(self.play(client, chat_id), name=f"retry_play_{chat_id}")


    async def _handle_transition_play_error(
        self,
        client,
        chat_id: int,
        exc: BaseException,
        notify_chat_id: int,
        err_text: str,
        mystic=None,
    ) -> None:
        from AnnieXMedia.core.self_heal import (
            is_permanent_auth_error,
            mark_assistant_revoked,
            report_and_heal_error,
        )

        LOGGER(__name__).warning(
            f"Stream transition error in {chat_id}: {_format_call_error(exc)}"
        )
        if is_permanent_auth_error(exc):
            await mark_assistant_revoked(
                self._slot_index_for(client), exc, source="play_transition"
            )
        else:
            report_and_heal_error(exc, source="play_transition", chat_id=chat_id)
        if mystic is not None:
            with contextlib.suppress(Exception):
                await mystic.edit_text(
                    err_text,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
        else:
            with contextlib.suppress(Exception):
                await app.send_message(notify_chat_id, text=err_text)
        client_for_retry = None if is_permanent_auth_error(exc) else client
        return await self._abort_failed_track(client_for_retry, chat_id)

    @capture_internal_err
    async def pause_stream(self, chat_id: int) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return
            await assistant.pause(chat_id)
            if db.get(chat_id) and isinstance(db[chat_id][0], dict):
                db[chat_id][0]["_paused_at"] = time.time()
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.party_sync import schedule_mirror_event

                schedule_mirror_event(chat_id, "pause")

    @capture_internal_err
    async def resume_stream(self, chat_id: int) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return
            await assistant.resume(chat_id)
            if db.get(chat_id) and isinstance(db[chat_id][0], dict):
                paused_at = float(db[chat_id][0].pop("_paused_at", 0.0) or 0.0)
                if paused_at > 0 and db[chat_id][0].get("played_started_at"):
                    db[chat_id][0]["played_started_at"] += max(0.0, time.time() - paused_at)
                elif not db[chat_id][0].get("played_started_at"):
                    db[chat_id][0]["played_started_at"] = time.time()
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.party_sync import schedule_mirror_event

                schedule_mirror_event(chat_id, "resume")

    @capture_internal_err
    async def mute_stream(self, chat_id: int) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return
            await assistant.mute(chat_id)
            if len(mute) > 2048:
                mute.clear()
            mute[chat_id] = True

    @capture_internal_err
    async def unmute_stream(self, chat_id: int) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return
            await assistant.unmute(chat_id)
            if len(mute) > 2048:
                mute.clear()
            mute[chat_id] = False

    @capture_internal_err
    async def stop_stream(self, chat_id: int) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            await _clear_(chat_id)
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.party_sync import schedule_mirror_event

                schedule_mirror_event(chat_id, "stop")
            if chat_id not in self.active_calls or assistant is None:
                self.active_calls.discard(chat_id)
                return
            try:
                await asyncio.wait_for(assistant.leave_call(chat_id), timeout=5.0)
            except Exception:
                pass
            finally:
                self.active_calls.discard(chat_id)

    @capture_internal_err
    async def force_stop_stream(self, chat_id: int) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            try:
                check = db.get(chat_id)
                if check:
                    popped = check.pop(0)
                    if popped:
                        await auto_clean(popped)
            except (IndexError, KeyError):
                pass
            await _clear_(chat_id)
            self.active_calls.discard(chat_id)
            if assistant is None:
                return
            with contextlib.suppress(Exception):
                await asyncio.wait_for(assistant.leave_call(chat_id), timeout=5.0)

    @capture_internal_err
    async def skip_stream(self, chat_id: int, link: str, video: Union[bool, str] = None, image: Union[bool, str] = None) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return
            if chat_id not in chat_video_quality:
                await sync_chat_video_quality(chat_id)
            if chat_id not in chat_audio_flags:
                await sync_chat_audio_flags(chat_id)
            self._mark_transition(chat_id)
            stream = dynamic_media_stream(path=link, video=bool(video), chat_id=chat_id)
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            self._mark_transition(chat_id)
            if db.get(chat_id) and isinstance(db[chat_id][0], dict):
                db[chat_id][0]["played_started_at"] = time.time()

    @capture_internal_err
    async def vc_users(self, chat_id: int) -> list:
        assistant = await group_assistant(self, chat_id)
        if assistant is None:
            return []
        participants = await assistant.get_participants(chat_id) or []
        return [
            p.user_id
            for p in participants
            if not getattr(p, "muted", getattr(p, "is_muted", False))
        ]

    @capture_internal_err
    async def seek_stream(self, chat_id: int, file_path: str, to_seek: str, duration: str, mode: str) -> None:
        to_s = str(to_seek).strip()
        dur_s = str(duration).strip()
        if not _TIME_STR_RE.match(to_s) or not _TIME_STR_RE.match(dur_s):
            raise AssistantErr("Invalid seek bounds.")
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return
            self._mark_transition(chat_id)
            ffmpeg_params = f"-ss {to_s} -to {dur_s}"
            is_video = mode == "video"
            stream = dynamic_media_stream(
                path=file_path,
                video=is_video,
                ffmpeg_params=ffmpeg_params,
                chat_id=chat_id,
            )
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            self._mark_transition(chat_id)
            if db.get(chat_id) and isinstance(db[chat_id][0], dict):
                db[chat_id][0]["played_started_at"] = time.time()

    @capture_internal_err
    async def apply_video_quality(self, chat_id: int, mode: str) -> str:
        """Persist per-chat VideoQuality ('auto'|'480p'|'720p') and refresh active video VC if any."""
        clean = await set_video_quality(chat_id, mode)
        if len(chat_video_quality) > 2048:
            chat_video_quality.clear()
        chat_video_quality[chat_id] = clean
        track_ref = None
        track_snap = None
        async with self._lock_for(chat_id):
            playing = db.get(chat_id) or []
            if playing and isinstance(playing[0], dict) and str(playing[0].get("streamtype") or "") == "video":
                track_ref = playing[0]
                track_snap = dict(track_ref)
        if track_ref is None or track_snap is None:
            return clean

        old_file = str(track_snap.get("file") or "")
        src, direct, _is_live = await resolve_track_source(track_snap, is_video=True, prefer_download=True)
        if not src:
            return clean

        async with self._lock_for(chat_id):
            playing = db.get(chat_id) or []
            if not (playing and playing[0] is track_ref):
                return clean
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return clean
            if direct and "vid_" in old_file:
                if old_file in config.autoclean:
                    with contextlib.suppress(ValueError):
                        config.autoclean.remove(old_file)
                track_ref["file"] = src
                if not str(src).startswith(("http://", "https://")) and src not in config.autoclean:
                    config.autoclean.append(src)
            is_playing_now = await is_music_playing(chat_id)
            elapsed = get_track_elapsed_seconds(track_ref, is_playing=is_playing_now)
            dur_sec = max(0, int(track_ref.get("seconds") or 0))
            base_p = f"-ss {seconds_to_min(elapsed)}" if (2 < elapsed < max(dur_sec - 4, 0)) else None
            stream = dynamic_media_stream(path=src, video=True, ffmpeg_params=base_p, chat_id=chat_id)
            self._mark_transition(chat_id)
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            self._mark_transition(chat_id)
            track_ref["played_started_at"] = time.time()
        return clean

    @capture_internal_err
    async def apply_audio_settings(
        self,
        chat_id: int,
        fx: Optional[str] = None,
        volume: Optional[int] = None,
        speed: Optional[float] = None,
        autolevel: Optional[bool] = None,
        trim: Optional[bool] = None,
    ) -> dict[str, Union[str, int, float, bool]]:
        playing_pre = db.get(chat_id) or []
        track_pre = playing_pre[0] if playing_pre and isinstance(playing_pre[0], dict) else None
        resolved_src: Optional[tuple[str, dict, str]] = None
        if track_pre is not None:
            fp_pre = str(track_pre.get("file") or track_pre.get("speed_path") or "")
            vid_pre = str(track_pre.get("vidid") or "")
            is_vid_pre = str(track_pre.get("streamtype") or "audio") == "video"
            if "live_" in fp_pre and vid_pre:
                n, live_link = await YouTube.video(vid_pre, True)
                if n == 0 or not live_link:
                    raise AssistantErr("Could not reload live stream for audio settings.")
                resolved_src = ("live", track_pre, live_link)
            elif "vid_" in fp_pre and is_valid_vidid(vid_pre):
                dl_path, _ = await YouTube.download(
                    vid_pre, None, video=is_vid_pre, videoid=vid_pre, title=str(track_pre.get("title") or "")
                )
                if not dl_path:
                    raise AssistantErr("Could not reload stream for audio settings.")
                resolved_src = ("vid", track_pre, dl_path)

        async with self._lock_for(chat_id):
            cur = get_audio_settings(chat_id)
            prev_cfg = dict(cur)
            cur_flags = dict(chat_audio_flags.get(chat_id) or await sync_chat_audio_flags(chat_id))
            prev_flags = dict(cur_flags)
            new_fx = str(cur["fx"])
            new_vol = int(cur["volume"])
            new_spd = float(cur.get("speed") or 1.0)
            if fx is not None:
                cand_fx = str(fx).strip().lower()
                if cand_fx not in AUDIO_FX_FILTERS:
                    raise AssistantErr("Unsupported audio filter preset.")
                new_fx = cand_fx
            if volume is not None:
                try:
                    new_vol = max(10, min(200, int(volume)))
                except (TypeError, ValueError):
                    raise AssistantErr("Volume must be between 10 and 200.")
            if speed is not None:
                try:
                    new_spd = round(max(0.5, min(2.0, float(speed))), 2)
                except (TypeError, ValueError):
                    raise AssistantErr("Speed must be between 0.5 and 2.0.")
            if autolevel is not None:
                cur_flags["autolevel"] = bool(autolevel)
                await set_autolevel(chat_id, cur_flags["autolevel"])
            if trim is not None:
                cur_flags["trim"] = bool(trim)
                await set_autotrim(chat_id, cur_flags["trim"])

            chat_audio_fx[chat_id] = {"fx": new_fx, "volume": new_vol, "speed": new_spd}
            chat_audio_flags[chat_id] = cur_flags
            playing = db.get(chat_id) or []
            if not playing or not isinstance(playing[0], dict):
                return {"fx": new_fx, "volume": new_vol, "speed": new_spd, **cur_flags}

            track = playing[0]
            file_path = str(track.get("file") or track.get("speed_path") or "")
            vidid = str(track.get("vidid") or "")
            is_video = str(track.get("streamtype") or "audio") == "video"
            if resolved_src and resolved_src[1] is track:
                if resolved_src[0] == "live":
                    file_path = resolved_src[2]
                else:
                    dl_path = resolved_src[2]
                    file_path = dl_path
                    if not str(dl_path).startswith(("http://", "https://")):
                        if track.get("file") in config.autoclean:
                            with contextlib.suppress(ValueError):
                                config.autoclean.remove(track.get("file"))
                        track["file"] = dl_path
                        if dl_path not in config.autoclean:
                            config.autoclean.append(dl_path)
            elif "live_" in file_path and vidid:
                n, live_link = await YouTube.video(vidid, True)
                if n == 0 or not live_link:
                    chat_audio_fx[chat_id] = prev_cfg
                    chat_audio_flags[chat_id] = prev_flags
                    raise AssistantErr("Could not reload live stream for audio settings.")
                file_path = live_link
            elif "vid_" in file_path and is_valid_vidid(vidid):
                dl_path, _ = await YouTube.download(
                    vidid, None, video=is_video, videoid=vidid, title=str(track.get("title") or "")
                )
                if not dl_path:
                    chat_audio_fx[chat_id] = prev_cfg
                    chat_audio_flags[chat_id] = prev_flags
                    raise AssistantErr("Could not reload stream for audio settings.")
                file_path = dl_path
                if not str(dl_path).startswith(("http://", "https://")):
                    if track.get("file") in config.autoclean:
                        with contextlib.suppress(ValueError):
                            config.autoclean.remove(track.get("file"))
                    track["file"] = dl_path
                    if dl_path not in config.autoclean:
                        config.autoclean.append(dl_path)
            elif "index_" in file_path:
                file_path = vidid

            if not file_path:
                return {"fx": new_fx, "volume": new_vol, "speed": new_spd, **cur_flags}

            played = max(0, int(track.get("played") or 0))
            prev_track_snap = {
                "dur": track.get("dur"),
                "seconds": track.get("seconds"),
                "speed_path": track.get("speed_path"),
                "speed": track.get("speed"),
            }
            if track.get("speed_path") and abs(float(track.get("speed") or 1.0) - 1.0) >= 0.01:
                played = max(0, int(played * float(track.get("speed") or 1.0)))
                if track.get("old_dur"):
                    track["dur"] = track["old_dur"]
                    track["seconds"] = track.get("old_second", track.get("seconds"))
                track["speed_path"] = None
                track["speed"] = 1.0

            dur_sec = max(0, int(track.get("seconds") or 0))
            base_params = None
            if 2 < played < max(dur_sec - 4, 0):
                base_params = f"-ss {seconds_to_min(played)}"

            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                return {"fx": new_fx, "volume": new_vol, "speed": new_spd, **cur_flags}
            stream = dynamic_media_stream(
                path=file_path,
                video=is_video,
                ffmpeg_params=base_params,
                chat_id=chat_id,
            )
            self._mark_transition(chat_id)
            try:
                await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            except Exception:
                chat_audio_fx[chat_id] = prev_cfg
                chat_audio_flags[chat_id] = prev_flags
                for k, v in prev_track_snap.items():
                    track[k] = v
                raise
            self._mark_transition(chat_id)
            track["speed"] = new_spd
            track["played"] = played
            track["played_started_at"] = time.time()
            if not await is_music_playing(chat_id):
                await music_on(chat_id)
            schedule_snapshot_save(chat_id, force=True)
            return {"fx": new_fx, "volume": new_vol, "speed": new_spd, **cur_flags}

    @capture_internal_err
    async def speedup_stream(self, chat_id: int, file_path: str, speed: float, playing: list) -> None:
        if not isinstance(playing, list) or not playing or not isinstance(playing[0], dict):
            raise AssistantErr("Invalid stream info for speedup.")

        try:
            spd = float(speed)
        except (ValueError, TypeError):
            raise AssistantErr("Invalid speed value.")
        if not (0.5 <= spd <= 2.0):
            raise AssistantErr("Speed must be between 0.5x and 2.0x.")
        if file_path.startswith(("http://", "https://")) and not await is_safe_http_url(file_path):
            raise AssistantErr("Unsafe or unsupported stream URL.")

        raw_base = os.path.basename(file_path.split("?", 1)[0])
        stem_b, ext_b = os.path.splitext(raw_base)
        if file_path.startswith(("http://", "https://")) or len(raw_base) > 80 or not stem_b:
            safe_ext = ext_b if (ext_b and len(ext_b) <= 10 and ext_b[1:].isalnum()) else ".mp3"
            base = f"{hashlib.sha256(file_path.encode('utf-8', 'ignore')).hexdigest()[:24]}{safe_ext}"
        else:
            base = raw_base
        chatdir = os.path.join("playback", str(spd))
        await asyncio.to_thread(os.makedirs, chatdir, exist_ok=True)
        out = os.path.join(chatdir, base)
        head_snap = playing[0]
        is_video = head_snap.get("streamtype") == "video"

        if not os.path.exists(out):
            stem, ext = os.path.splitext(out)
            part_out = f"{stem}.part.{uuid.uuid4().hex[:8]}{ext or '.mp3'}"
            cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", file_path]
            if is_video:
                cmd.extend(["-filter:v", f"setpts={1.0 / spd:.4f}*PTS"])
            cmd.extend(["-filter:a", f"atempo={spd}", part_out])

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                _, stderr = await asyncio.wait_for(proc.communicate(), timeout=120.0)
            except asyncio.TimeoutError:
                with contextlib.suppress(Exception):
                    proc.kill()
                    await proc.communicate()
                if os.path.exists(part_out):
                    with contextlib.suppress(OSError):
                        await asyncio.to_thread(os.remove, part_out)
                raise AssistantErr("Audio speed processing timed out.")
            except asyncio.CancelledError:
                with contextlib.suppress(Exception):
                    proc.kill()
                    await proc.wait()
                if os.path.exists(part_out):
                    with contextlib.suppress(OSError):
                        await asyncio.to_thread(os.remove, part_out)
                raise

            if proc.returncode != 0 or not os.path.exists(part_out):
                if os.path.exists(part_out):
                    with contextlib.suppress(OSError):
                        await asyncio.to_thread(os.remove, part_out)
                err_txt = stderr.decode("utf-8", errors="ignore")[:200] if stderr else "Unknown ffmpeg error"
                raise AssistantErr(f"Speed conversion failed: {err_txt}")
            await asyncio.to_thread(os.replace, part_out, out)

        dur_res = await asyncio.to_thread(check_duration, out)
        try:
            dur = int(float(dur_res))
        except (ValueError, TypeError):
            dur = 0

        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            if assistant is None:
                raise AssistantErr("No assistant connected.")
            cur_list = db.get(chat_id)
            if not cur_list or cur_list[0].get("file") != file_path:
                raise AssistantErr("Stream mismatch during speedup.")
            cur_head = cur_list[0]
            cur_speed = float(cur_head.get("speed") or 1.0)
            base_played = int(float(cur_head.get("played") or 0) * cur_speed)
            played, con_seconds = speed_converter(base_played, spd)
            duration_min = seconds_to_min(dur)
            ffmpeg_params = (
                f"-ss {played} -to {duration_min}"
                if duration_min not in ("-", "00:00") and played != "-"
                else None
            )
            stream = dynamic_media_stream(path=out, video=is_video, ffmpeg_params=ffmpeg_params, chat_id=chat_id)
            self._mark_transition(chat_id)
            await asyncio.wait_for(assistant.play(chat_id, stream), timeout=45.0)
            self._mark_transition(chat_id)
            cur_head.setdefault("old_dur", cur_head.get("dur"))
            cur_head.setdefault("old_second", cur_head.get("seconds"))
            cur_head.update({
                "played": con_seconds,
                "played_started_at": time.time(),
                "dur": duration_min,
                "seconds": dur,
                "speed_path": out,
                "speed": spd,
            })
            if out not in config.autoclean:
                config.autoclean.append(out)


    async def stream_call(self, link: str) -> None:
        assistant = await group_assistant(self, config.LOGGER_ID)
        if assistant is None:
            return
        try:
            await asyncio.wait_for(assistant.play(config.LOGGER_ID, MediaStream(link)), timeout=15.0)
            await asyncio.sleep(2)
        finally:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(assistant.leave_call(config.LOGGER_ID), timeout=5.0)

    def _slot_index_for(self, assistant) -> Optional[int]:
        for idx, slot in enumerate(
            (self.one, self.two, self.three, self.four, self.five), 1
        ):
            if slot is assistant:
                return idx
        return None

    @capture_internal_err
    async def join_call(
        self,
        chat_id: int,
        original_chat_id: int,
        link: str,
        video: Union[bool, str] = None,
        image: Union[bool, str] = None,
        ffmpeg_params: Optional[str] = None,
    ) -> None:
        async with self._lock_for(chat_id):
            assistant = await group_assistant(self, chat_id)
            lang = await get_lang(chat_id)
            _ = get_string(lang)
            if assistant is None:
                raise AssistantErr(_["call_10"])
            await sync_chat_video_quality(chat_id)
            await sync_chat_audio_flags(chat_id)
            stream = dynamic_media_stream(
                path=link, video=bool(video), ffmpeg_params=ffmpeg_params, chat_id=chat_id
            )

            for attempt in range(2):
                try:
                    self._mark_transition(chat_id)
                    await self._play_stream_with_recovery(assistant, chat_id, stream)
                    self._mark_transition(chat_id)
                    break
                except (NoActiveGroupCall, ChatAdminRequired):
                    raise AssistantErr(_["call_8"])
                except NoAudioSourceFound:
                    raise AssistantErr(_["call_11"])
                except NoVideoSourceFound:
                    raise AssistantErr(_["call_12"])
                except (ConnectionNotFound, TelegramServerError):
                    raise AssistantErr(_["call_10"])
                except FloodWait as fw:
                    raise AssistantErr(
                        f"ᴜɴᴀʙʟᴇ ᴛᴏ ᴊᴏɪɴ ᴛʜᴇ ɢʀᴏᴜᴘ ᴄᴀʟʟ.\nRᴇᴀsᴏɴ: FloodWait ({getattr(fw, 'value', '?')}s)"
                    )
                except Exception as e:
                    from AnnieXMedia.core.self_heal import (
                        is_permanent_auth_error,
                        mark_assistant_revoked,
                    )

                    if is_permanent_auth_error(e):
                        bad_slot = self._slot_index_for(assistant)
                        await mark_assistant_revoked(bad_slot, e, source="join_call")
                        if attempt == 0:
                            await set_calls_assistant(chat_id, exclude_slot=bad_slot)
                            failover = await group_assistant(self, chat_id)
                            if failover is not None and failover is not assistant:
                                LOGGER(__name__).warning(
                                    f"Failover in {chat_id}: switching to assistant slot {self._slot_index_for(failover)}"
                                )
                                with contextlib.suppress(Exception):
                                    from AnnieXMedia.core.assistant_helper import ensure_assistant_in_chat

                                    await ensure_assistant_in_chat(chat_id, _allow_failover=False)
                                assistant = failover
                                continue
                        raise AssistantErr(
                            "ᴜɴᴀʙʟᴇ ᴛᴏ ᴊᴏɪɴ ᴛʜᴇ ɢʀᴏᴜᴘ ᴄᴀʟʟ.\n"
                            "Rᴇᴀsᴏɴ: Assistant session invalidated/expired on Telegram (AuthKeyDuplicated). "
                            "Owner has been alerted to refresh STRING_SESSION."
                        )
                    reason = _format_call_error(e)
                    LOGGER(__name__).warning(f"join_call failed in {chat_id}: {reason}")
                    raise AssistantErr(
                        f"ᴜɴᴀʙʟᴇ ᴛᴏ ᴊᴏɪɴ ᴛʜᴇ ɢʀᴏᴜᴘ ᴄᴀʟʟ.\nRᴇᴀsᴏɴ: {reason}"
                    )
            self._fail_streaks.pop(chat_id, None)
            self.active_calls.add(chat_id)
            await add_active_chat(chat_id)
            await music_on(chat_id)
            if video:
                await add_active_video_chat(chat_id)

            if await is_autoend() and not await is_247(chat_id):
                try:
                    users = len(await assistant.get_participants(chat_id))
                except Exception:
                    users = 0
                if users <= 1:
                    autoend[chat_id] = datetime.now() + timedelta(minutes=1)


    @capture_internal_err
    async def play(self, client, chat_id: int) -> None:
        async with self._lock_for(chat_id):
            card_job = await self._play_unlocked(client, chat_id)
        if card_job is not None:
            orig_cid, track_ref, lang_map, bot_u = card_job
            await send_now_playing_card(
                orig_cid,
                track_ref,
                lang_map,
                bot_username=bot_u,
            )

    async def _play_unlocked(self, client, chat_id: int):
        if client is None:
            client = await group_assistant(self, chat_id)
        if client is None:
            await _clear_(chat_id)
            self.active_calls.discard(chat_id)
            return

        check = db.get(chat_id)
        popped = None
        loop = await get_loop(chat_id)
        try:
            if not check:
                await _clear_(chat_id)
                if chat_id in self.active_calls:
                    try:
                        await asyncio.wait_for(client.leave_call(chat_id), timeout=5.0)
                    except Exception:
                        pass
                    finally:
                        self.active_calls.discard(chat_id)
                return

            prev_track = dict(check[0]) if isinstance(check[0], dict) else None
            if loop == 0:
                popped = check.pop(0)
            else:
                loop = loop - 1
                await set_loop(chat_id, loop)

            if popped:
                await auto_clean(popped)

            if not check and prev_track:
                prev_orig = int(prev_track.get("chat_id") or chat_id)
                ap_on = await is_autoplay(chat_id)
                if ap_on and prev_orig != chat_id:
                    ap_on = await is_autoplay(prev_orig)
                if ap_on:
                    await queue_smart_autoplay_track(chat_id, prev_track)
                    check = db.get(chat_id)

            if not check:
                await _clear_(chat_id)
                if chat_id in self.active_calls:
                    try:
                        await asyncio.wait_for(client.leave_call(chat_id), timeout=5.0)
                    except Exception:
                        pass
                    finally:
                        self.active_calls.discard(chat_id)
                return
        except Exception:
            try:
                await _clear_(chat_id)
                if chat_id in self.active_calls:
                    await asyncio.wait_for(client.leave_call(chat_id), timeout=5.0)
            except Exception:
                pass
            finally:
                self.active_calls.discard(chat_id)
            return
        else:
            queued = check[0]["file"]
            language = await get_lang(chat_id)
            _ = get_string(language)
            title = (check[0]["title"]).title()
            safe_title = html.escape(title[:23])
            user = sanitize_telegram_user_html(check[0].get("by"))
            original_chat_id = check[0]["chat_id"]
            streamtype = check[0]["streamtype"]
            videoid = check[0]["vidid"]
            check[0]["played"] = 0
            check[0]["_played_f"] = 0.0
            check[0].pop("_seeker_last_int", None)
            check[0]["played_started_at"] = time.time()
            self._mark_transition(chat_id)
            record_played_track(chat_id, check[0])
            schedule_snapshot_save(chat_id, force=True)

            exis = (check[0]).get("old_dur")
            if exis:
                check[0]["dur"] = exis
                check[0]["seconds"] = check[0]["old_second"]
                check[0]["speed_path"] = None
                check[0]["speed"] = 1.0

            video = str(streamtype) == "video"
            language, _, _ = await asyncio.gather(
                get_lang(chat_id),
                sync_chat_video_quality(chat_id, original_chat_id),
                sync_chat_audio_flags(chat_id, original_chat_id),
            )
            _ = get_string(language)

            mystic = None
            if "vid_" in queued:
                with contextlib.suppress(Exception):
                    mystic = await app.send_message(original_chat_id, _["call_7"])

            src, direct, _is_live = await resolve_track_source(
                check[0], is_video=video, mystic=mystic, prefer_download=True
            )
            if not src:
                if mystic:
                    with contextlib.suppress(Exception):
                        await mystic.edit_text(
                            _["call_6"], link_preview_options=LinkPreviewOptions(is_disabled=True)
                        )
                elif "live_" in queued:
                    with contextlib.suppress(Exception):
                        await app.send_message(original_chat_id, text=_["call_6"])
                return await self._abort_failed_track(client, chat_id)

            stream = dynamic_media_stream(path=src, video=video, chat_id=chat_id)
            try:
                self._mark_transition(chat_id)
                await asyncio.wait_for(client.play(chat_id, stream), timeout=45.0)
                self._mark_transition(chat_id)
                if chat_id in db and db[chat_id]:
                    db[chat_id][0]["played_started_at"] = time.time()
                self._fail_streaks.pop(chat_id, None)
            except Exception as exc:
                return await self._handle_transition_play_error(
                    client, chat_id, exc, original_chat_id, _["call_6"], mystic=mystic
                )

            if direct and "vid_" in str(queued) and chat_id in db and db[chat_id]:
                old_q = db[chat_id][0].get("file")
                if old_q and old_q != src and old_q in config.autoclean:
                    with contextlib.suppress(ValueError):
                        config.autoclean.remove(old_q)
                db[chat_id][0]["file"] = src
                if not str(src).startswith(("http://", "https://")) and src not in config.autoclean:
                    config.autoclean.append(src)
            if mystic:
                with contextlib.suppress(Exception):
                    await mystic.delete()

            card_job = None
            if chat_id in db and db[chat_id]:
                db[chat_id][0]["_vc_chat_id"] = chat_id
                card_job = (original_chat_id, db[chat_id][0], _, self._bot_username())
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core.party_sync import maybe_queue_autodj_bump, schedule_mirror_event

                    schedule_mirror_event(chat_id, "play", db[chat_id][0])
                    spawn_task(
                        maybe_queue_autodj_bump(
                            original_chat_id,
                            str(db[chat_id][0].get("title") or ""),
                            str(db[chat_id][0].get("by") or "Member"),
                        ),
                        name=f"autodj_{chat_id}",
                    )

            if chat_id in db and len(db[chat_id]) >= 2:
                with contextlib.suppress(Exception):
                    schedule_prefetch_next(chat_id)
            return card_job

    async def start(self) -> None:
        LOGGER(__name__).info("Starting PyTgCalls Clients...")
        self._ensure_clients()
        clients = [(idx, c) for idx, c in enumerate((self.one, self.two, self.three, self.four, self.five), 1) if c]

        async def _start_one(idx: int, c) -> None:
            for attempt in range(2):
                try:
                    await c.start()
                    return
                except Exception as exc:
                    if attempt == 0 and "already initialized" in str(exc).lower():
                        await asyncio.sleep(1.0)
                        continue
                    LOGGER(__name__).error(f"Failed to start PyTgCalls client {idx}: {_format_call_error(exc)}")
                    return

        await asyncio.gather(*(_start_one(idx, c) for idx, c in clients))

    async def stop(self) -> None:
        clients = [c for c in (self.one, self.two, self.three, self.four, self.five) if c]

        async def _stop_one(c) -> None:
            with contextlib.suppress(Exception):
                await c.stop()

        await asyncio.gather(*(_stop_one(c) for c in clients))
        self.active_calls.clear()

    @capture_internal_err
    async def ping(self) -> str:
        pings = []
        for client in (self.one, self.two, self.three, self.four, self.five):
            if client:
                try:
                    pings.append(client.ping)
                except Exception:
                    pass
        return str(round(sum(pings) / len(pings), 3)) if pings else "0.0"

    @capture_internal_err
    async def decorators(self) -> None:
        assistants = list(filter(None, [self.one, self.two, self.three, self.four, self.five]))

        CRITICAL = (
            ChatUpdate.Status.KICKED
            | ChatUpdate.Status.LEFT_GROUP
            | ChatUpdate.Status.CLOSED_VOICE_CHAT
        )

        async def _advance_on_stream_end(cid: int) -> None:
            try:
                async with self._lock_for(cid):
                    if (time.monotonic() - self._last_transition_ts.get(cid, 0.0)) < 2.5:
                        return
                    assistant = await group_assistant(self, cid)
                    await self._play_unlocked(assistant, cid)
            except Exception as exc:
                LOGGER(__name__).warning(
                    f"StreamEnded recovery failed for {cid}: {redact_secrets(str(exc))[:180]}"
                )
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core.self_heal import report_and_heal_error

                    report_and_heal_error(exc, source="stream_ended", chat_id=cid)

        async def unified_update_handler(client, update: Update) -> None:
            chat_id = getattr(update, "chat_id", None)
            try:
                if isinstance(update, StreamEnded):
                    if chat_id is None:
                        return
                    if update.stream_type in (StreamEnded.Type.AUDIO, StreamEnded.Type.VIDEO):
                        if self._lock_for(chat_id).locked():
                            spawn_task(_advance_on_stream_end(chat_id), name=f"stream_end_{chat_id}")
                            return
                        if (time.monotonic() - self._last_transition_ts.get(chat_id, 0.0)) < 2.5:
                            return
                        assistant = await group_assistant(self, chat_id)
                        await self.play(assistant, chat_id)
                elif isinstance(update, ChatUpdate):
                    if chat_id is None:
                        return
                    status = update.status
                    if (status & ChatUpdate.Status.LEFT_CALL) or (status & CRITICAL):
                        await self.stop_stream(chat_id)
                        return
            except Exception as exc:
                LOGGER(__name__).warning(
                    f"PyTgCalls update recovery for {chat_id or '?'}: {redact_secrets(str(exc))[:180]}"
                )
                with contextlib.suppress(Exception):
                    from AnnieXMedia.core.self_heal import report_and_heal_error

                    report_and_heal_error(
                        exc,
                        source="pytgcalls_update",
                        chat_id=chat_id if isinstance(chat_id, int) else None,
                    )

        for assistant in assistants:
            assistant.on_update()(unified_update_handler)


StreamController = Call()
