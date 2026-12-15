# Authored By Certified Coders © 2025
import asyncio
import contextlib
import glob
import hashlib
import html
import os
import re
import shutil
import tempfile
import time
import uuid
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote, urljoin, urlparse

import aiofiles
import aiohttp

from AnnieXMedia.core.dir import CACHE_DIR, DOWNLOAD_DIR
from AnnieXMedia.core import http_pool as _http_pool
from AnnieXMedia.core.http_pool import get_http_session

close_http_session = _http_pool.close_http_session
from AnnieXMedia.core.security import is_safe_http_url, resolve_safe_target, safe_path_under, sanitize_ext, sanitize_id_token
from AnnieXMedia.utils.cookie_handler import get_valid_cookie_file
from AnnieXMedia.utils.tuning import CHUNK_SIZE, LOW_RESOURCE_HOST, SEM
from config import API_KEY, API_URL, VIDEO_API_URL
from AnnieXMedia.logging import LOGGER

LOGGER = LOGGER(__name__)

USE_AUDIO_API = bool(API_URL and API_KEY)
USE_VIDEO_API = bool(VIDEO_API_URL and API_KEY)
_inflight: Dict[str, asyncio.Future] = {}
_inflight_lock = asyncio.Lock()
YOUTUBE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")
waterfall_stats: Dict[str, object] = {"rescues": 0, "yt_bot_blocks": 0, "sources": {}}
_YT_BOT_COOLDOWN_SEC = 180.0
_yt_bot_blocked_until: float = 0.0


def note_yt_bot_block() -> None:
    """Pause cookie-less YouTube audio retries briefly so fallbacks resolve immediately."""
    global _yt_bot_blocked_until
    _yt_bot_blocked_until = time.monotonic() + _YT_BOT_COOLDOWN_SEC
    waterfall_stats["yt_bot_blocks"] = int(waterfall_stats.get("yt_bot_blocks", 0)) + 1


def get_yt_bot_cooldown_sec() -> int:
    remaining = _yt_bot_blocked_until - time.monotonic()
    return max(0, int(remaining)) if remaining > 0 else 0


def clear_yt_bot_cooldown() -> None:
    global _yt_bot_blocked_until
    _yt_bot_blocked_until = 0.0


def _record_waterfall_rescue(source: str) -> None:
    waterfall_stats["rescues"] = int(waterfall_stats.get("rescues", 0)) + 1
    srcs = waterfall_stats.setdefault("sources", {})
    if isinstance(srcs, dict):
        srcs[source] = int(srcs.get(source, 0)) + 1


def log_download_source(title: str, source: str) -> None:
    LOGGER.info(f"Track '{title}' - Downloaded by {source}")


def extract_video_id(link: str) -> str:
    if not link:
        return ""
    s = link.strip()
    if YOUTUBE_ID_RE.match(s):
        return s
    low = s.lower()
    if not re.match(r"^https?://(?:[\w-]+\.)?(?:youtube\.com|youtu\.be)/", low):
        return ""
    if "v=" in s:
        cand = s.split("v=", 1)[1].split("&", 1)[0].split("#", 1)[0]
        return cand if YOUTUBE_ID_RE.match(cand) else ""
    last = s.rstrip("/").split("/")[-1].split("?", 1)[0].split("#", 1)[0]
    return last if YOUTUBE_ID_RE.match(last) else ""


def get_cookie_file() -> Optional[str]:
    return get_valid_cookie_file()


def find_cached_file(video_id: str, media_type: str = "audio") -> Optional[str]:
    if not video_id:
        return None
    if media_type == "video":
        candidates = [f"{DOWNLOAD_DIR}/{video_id}.v.{ext}" for ext in ("mp4", "mkv", "webm")]
    else:
        candidates = [f"{DOWNLOAD_DIR}/{video_id}.{ext}" for ext in ("mp3", "m4a", "webm", "ogg", "mp4", "mkv")]
    for path in candidates:
        try:
            if os.path.isfile(path) and os.path.getsize(path) >= 2048:
                return path
        except OSError:
            continue
    return None


def get_ytdlp_base_opts() -> Dict[str, object]:
    opts = {
        "outtmpl": f"{DOWNLOAD_DIR}/%(id)s.%(ext)s",
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "overwrites": False,
        "continuedl": True,
        "noprogress": True,
        "concurrent_fragment_downloads": 3 if LOW_RESOURCE_HOST else 6,
        "http_chunk_size": 512 * 1024 if LOW_RESOURCE_HOST else (1 << 20),
        "socket_timeout": 15,
        "retries": 1,
        "fragment_retries": 1,
        "cachedir": str(CACHE_DIR),
        "ignoreerrors": False,
        "merge_output_format": "mp4",
        "max_filesize": 512 * 1024 * 1024,
    }
    if cookiefile := get_cookie_file():
        opts["cookiefile"] = cookiefile
    return opts


async def _stream_http_to_file(
    url: str,
    out_path: str,
    headers: Optional[Dict[str, str]] = None,
    max_bytes: int = 512 * 1024 * 1024,
    min_bytes: int = 4096,
    timeout_sec: int = 120,
) -> Optional[str]:
    """Stream HTTP(S) media safely (per-hop SSRF check, size bounds, atomic rename, cancel cleanup)."""
    if not url or not await is_safe_http_url(url):
        return None
    await asyncio.to_thread(os.makedirs, os.path.dirname(out_path) or DOWNLOAD_DIR, exist_ok=True)
    part_path = f"{out_path}.part.{uuid.uuid4().hex[:8]}"
    succeeded = False
    try:
        session = await get_http_session()
        current_url = url
        total = 0
        for _hop in range(5):
            ok_hop, hop_host, pinned_ip = await resolve_safe_target(current_url)
            if not ok_hop or not hop_host or not pinned_ip:
                return None
            parsed_hop = urlparse(current_url)
            hop_hdrs = dict(headers or {})
            req_url = current_url
            if _hop > 0 and parsed_hop.netloc.lower() != urlparse(url).netloc.lower():
                for hk in list(hop_hdrs.keys()):
                    if hk.lower() in ("authorization", "cookie", "x-api-key"):
                        hop_hdrs.pop(hk, None)
            if parsed_hop.scheme == "http":
                ip_h = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
                port_s = f":{parsed_hop.port}" if parsed_hop.port else ""
                req_url = parsed_hop._replace(netloc=f"{ip_h}{port_s}").geturl()
                hop_hdrs["Host"] = f"{parsed_hop.hostname}{port_s}"
            async with session.get(
                req_url,
                headers=hop_hdrs,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=timeout_sec),
            ) as resp:
                if resp.status in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("Location")
                    if not loc:
                        return None
                    current_url = urljoin(current_url, loc)
                    continue
                if resp.status not in (200, 206):
                    return None
                total = 0
                async with aiofiles.open(part_path, "wb") as f:
                    async for chunk in resp.content.iter_chunked(CHUNK_SIZE):
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > max_bytes:
                            raise ValueError("Remote media exceeded safety limit")
                        await f.write(chunk)
                break
        else:
            return None
        if total < min_bytes:
            return None
        await asyncio.to_thread(os.replace, part_path, out_path)
        exists = await asyncio.to_thread(os.path.exists, out_path)
        succeeded = bool(exists)
        return out_path if exists else None
    except asyncio.CancelledError:
        raise
    except Exception:
        return None
    finally:
        if not succeeded:
            with contextlib.suppress(OSError):
                if await asyncio.to_thread(os.path.exists, part_path):
                    await asyncio.to_thread(os.remove, part_path)


async def download_file(url: str, out_path: str) -> Optional[str]:
    return await _stream_http_to_file(
        url,
        out_path,
        max_bytes=512 * 1024 * 1024,
        min_bytes=4096,
        timeout_sec=120,
    )


async def _poll_api_download(
    poll_url: str,
    vid: str,
    is_video: bool,
    allowed_exts: Tuple[str, ...],
    default_ext: str,
) -> Optional[str]:
    try:
        session = await get_http_session()
        retries = 0
        transient_errs = 0
        while retries < 45:
            retries += 1
            async with session.get(poll_url, timeout=aiohttp.ClientTimeout(total=15)) as r:
                if r.status in (429, 500, 502, 503, 504) and transient_errs < 3:
                    transient_errs += 1
                    await asyncio.sleep(1.5 * transient_errs)
                    continue
                if r.status != 200:
                    return None
                try:
                    data = await r.json(content_type=None)
                except Exception:
                    return None
                if not isinstance(data, dict):
                    return None
                status = str(data.get("status", "")).lower()
                if status == "downloading":
                    await asyncio.sleep(1.0)
                    continue
                if status != "done":
                    return None
                dl_url = data.get("link")
                fmt = sanitize_ext(
                    f"x.{data.get('format', default_ext)}",
                    allowed=allowed_exts,
                    default=default_ext,
                )
                suffix = ".v" if is_video else ""
                out_path = f"{DOWNLOAD_DIR}/{vid}{suffix}.{fmt}"
                return await download_file(dl_url, out_path)
        return None
    except Exception:
        return None


async def api_download_audio(link: str) -> Optional[str]:
    if not USE_AUDIO_API:
        return None
    vid = extract_video_id(link)
    if not vid:
        return None
    poll_url = f"{API_URL}/song/{vid}?api={API_KEY}"
    return await _poll_api_download(
        poll_url,
        vid,
        is_video=False,
        allowed_exts=("mp3", "m4a", "webm", "ogg", "opus", "mp4"),
        default_ext="webm",
    )


async def api_download_video(link: str) -> Optional[str]:
    if not USE_VIDEO_API:
        return None
    vid = extract_video_id(link)
    if not vid:
        return None
    poll_url = f"{VIDEO_API_URL}/video/{vid}?api={API_KEY}"
    return await _poll_api_download(
        poll_url,
        vid,
        is_video=True,
        allowed_exts=("mp4", "mkv", "webm"),
        default_ext="mp4",
    )


def _is_valid_completed_media(path: str) -> bool:
    if not path:
        return False
    low = os.path.basename(path).lower()
    if ".part" in low or low.endswith((".tgpart", ".ytdl", ".temp", ".json")):
        return False
    try:
        return os.path.isfile(path) and os.path.getsize(path) >= 2048
    except OSError:
        return False


def get_final_path_from_info(
    info: Optional[Dict],
    vid_override: Optional[str] = None,
    search_dir: str = DOWNLOAD_DIR,
) -> Optional[str]:
    if not isinstance(info, dict):
        return None
    req_dls = info.get("requested_downloads")
    if isinstance(req_dls, list):
        for item in req_dls:
            fp = item.get("filepath") if isinstance(item, dict) else None
            if (
                isinstance(fp, str)
                and safe_path_under(search_dir, fp) is not None
                and _is_valid_completed_media(fp)
            ):
                return fp

    raw_vid = vid_override or info.get("id")
    vid = sanitize_id_token(str(raw_vid or ""), max_len=64)
    if not vid:
        return None
    raw_ext = info.get("ext")
    ext = sanitize_ext(f"x.{raw_ext}") if raw_ext else ""
    if ext:
        p = safe_path_under(search_dir, f"{vid}.{ext}")
        if p and _is_valid_completed_media(p):
            return p

    raw_matches = glob.glob(os.path.join(search_dir, f"{glob.escape(vid)}.*"))
    candidates = []
    for mp in raw_matches:
        if safe_path_under(search_dir, mp) is None or not _is_valid_completed_media(mp):
            continue
        try:
            candidates.append((os.path.getmtime(mp), mp))
        except OSError:
            continue
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1] if candidates else None


_NOISE_BRACKETS_RE = re.compile(
    r"[\(\[][^\)\]]*(official|lyrical?|video|audio|full\s+song|4k|hd|uhd|hq|mv|visualizer|status)[^\)\]]*[\)\]]",
    re.I,
)
_NOISE_WORDS_RE = re.compile(
    r"\b(official(\s+music)?(\s+video)?|lyrical|lyric\s*video|lyrics|full\s*(video\s+)?(song|video|audio)|music\s*video|video\s*song|audio\s*song|song\s+with\s+lyrics|4k|uhd|full\s*hd|t-series|zee\s*music(\s*company)?|yrf|sony\s*music(\s*india)?|tips\s*official|speed\s*records|vevo)\b",
    re.I,
)
_VARIANT_TOKENS = {
    "cover", "karaoke", "instrumental", "remix", "lofi", "lo-fi",
    "slowed", "reverb", "nightcore", "8d", "mashup", "sped",
    "ringtone", "reaction", "teaser", "trailer", "tutorial", "dj",
}
_AUDIUS_API = "https://api.audius.co"
_JIOSAAVN_SUMIT_API = "https://saavn.sumit.co"
_JIOSAAVN_OFFICIAL_API = "https://www.jiosaavn.com/api.php"
_JIOSAAVN_HEADERS = {
    "Referer": "https://www.jiosaavn.com/",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}


def _strip_noise(text: str) -> str:
    cleaned = _NOISE_BRACKETS_RE.sub(" ", text or "")
    cleaned = _NOISE_WORDS_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[\(\)\[\]{}]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" -|•,./")


def _build_search_queries(raw_title: str) -> List[str]:
    """Produce concise, ranked music queries from noisy YouTube video titles."""
    if not raw_title or not raw_title.strip():
        return []
    parts = [_strip_noise(p) for p in re.split(r"[|•]|//", raw_title) if _strip_noise(p)]
    candidates: List[str] = []
    if parts:
        p0_clean = " ".join(parts[0].split()[:7])
        candidates.append(p0_clean)
        if " - " in parts[0]:
            left, right = [s.strip() for s in parts[0].split(" - ", 1)]
            if left:
                candidates.append(left)
            if right:
                candidates.append(right)
        if len(parts) >= 2:
            p0_words = parts[0].split()
            p1_words = parts[1].split()
            if len(p0_words) + len(p1_words) <= 8:
                candidates.append(f"{parts[0]} {parts[1]}")
    else:
        cleaned = _strip_noise(raw_title)
        if cleaned:
            candidates.append(" ".join(cleaned.split()[:7]))

    seen = set()
    unique: List[str] = []
    for q in candidates:
        key = q.lower().strip()
        if key and key not in seen:
            seen.add(key)
            unique.append(q.strip())
    return unique


def _tokenize_alnum(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _score_track_candidate(
    query: str,
    raw_title: str,
    cand_title: str,
    duration: int,
    artist: str = "",
) -> float:
    if duration < 15:
        return -999.0
    q_tokens = _tokenize_alnum(query)
    raw_tokens = _tokenize_alnum(raw_title)
    cand_tokens = _tokenize_alnum(f"{cand_title} {artist}")
    if not q_tokens:
        return 0.0

    overlap = len(q_tokens & cand_tokens) / max(len(q_tokens), 1)
    score = overlap * 3.0
    if query.lower() in (cand_title or "").lower():
        score += 2.0
    if duration >= 60:
        score += 0.5
    elif duration < 45:
        score -= 2.5

    if artist:
        artist_toks = _tokenize_alnum(artist)
        if artist_toks and (artist_toks & raw_tokens):
            score += 0.8

    for vt in _VARIANT_TOKENS:
        if vt in cand_tokens and vt not in raw_tokens:
            score -= 3.5
    return score


async def _search_audius_best(queries: List[str], raw_title: str) -> Optional[Tuple[float, Dict]]:
    session = await get_http_session()
    best: Optional[Tuple[float, Dict]] = None

    async def _query_one(q: str):
        try:
            async with session.get(
                f"{_AUDIUS_API}/v1/tracks/search",
                params={"query": q, "app_name": "AnnieXMusic"},
                timeout=aiohttp.ClientTimeout(total=8),
            ) as resp:
                if resp.status != 200:
                    return q, []
                payload = await resp.json(content_type=None)
                tracks = payload.get("data") if isinstance(payload, dict) else None
                return q, tracks if isinstance(tracks, list) else []
        except Exception:
            return q, []

    results = await asyncio.gather(*(_query_one(q) for q in queries[:3]))
    for q, tracks in results:
        for track in tracks[:10]:
            if not isinstance(track, dict) or track.get("is_streamable") is False:
                continue
            tid = track.get("id")
            if not tid:
                continue
            try:
                dur = int(track.get("duration") or 0)
            except (ValueError, TypeError):
                dur = 0
            title = str(track.get("title") or "")
            artist = str((track.get("user") or {}).get("name") or "")
            sc = _score_track_candidate(q, raw_title, title, dur, artist)
            if best is None or sc > best[0]:
                best = (sc, track)

    return best


async def _download_http_audio(
    vid: str,
    ext: str,
    stream_url: str,
    headers: Optional[Dict[str, str]] = None,
) -> Optional[str]:
    safe_vid = sanitize_id_token(vid)
    safe_ext = sanitize_ext(f"x.{ext}", allowed=("mp3", "m4a", "webm", "ogg", "opus", "mp4"), default="mp3")
    if not stream_url or not safe_vid:
        return None
    return await _stream_http_to_file(
        stream_url,
        f"{DOWNLOAD_DIR}/{safe_vid}.{safe_ext}",
        headers=headers,
        max_bytes=256 * 1024 * 1024,
        min_bytes=16384,
        timeout_sec=90,
    )


async def _download_audius_track(vid: str, track: Dict) -> Optional[str]:
    tid = track.get("id")
    if not tid:
        return None
    stream_url = f"{_AUDIUS_API}/v1/tracks/{quote(str(tid), safe='')}/stream?app_name=AnnieXMusic"
    return await _download_http_audio(vid, "mp3", stream_url)


async def _resolve_jiosaavn_official_url(
    session: aiohttp.ClientSession, song_id: str
) -> Optional[str]:
    try:
        async with session.get(
            _JIOSAAVN_OFFICIAL_API,
            params={
                "__call": "song.getDetails",
                "cc": "in",
                "_marker": "0",
                "_format": "json",
                "pids": song_id,
            },
            headers=_JIOSAAVN_HEADERS,
            timeout=aiohttp.ClientTimeout(total=8),
        ) as resp:
            if resp.status != 200:
                return None
            payload = await resp.json(content_type=None)
    except Exception:
        return None

    song_obj = payload.get(song_id) if isinstance(payload, dict) else None
    if not isinstance(song_obj, dict):
        songs = payload.get("songs") if isinstance(payload, dict) else None
        song_obj = songs[0] if isinstance(songs, list) and songs else None
    if not isinstance(song_obj, dict):
        return None

    enc_url = song_obj.get("encrypted_media_url")
    if not enc_url:
        return None
    bitrate = "320" if str(song_obj.get("320kbps", "")).lower() == "true" else "160"

    try:
        async with session.get(
            _JIOSAAVN_OFFICIAL_API,
            params={
                "__call": "song.generateAuthToken",
                "url": enc_url,
                "bitrate": bitrate,
                "api_version": "4",
                "_format": "json",
                "ctx": "web6dot0",
                "_marker": "0",
            },
            headers=_JIOSAAVN_HEADERS,
            timeout=aiohttp.ClientTimeout(total=8),
        ) as resp:
            if resp.status != 200:
                return None
            tok_data = await resp.json(content_type=None)
    except Exception:
        return None

    auth_url = tok_data.get("auth_url") if isinstance(tok_data, dict) else None
    return str(auth_url) if auth_url and str(auth_url).startswith("http") else None


async def _search_jiosaavn_best(
    queries: List[str], raw_title: str
) -> Optional[Tuple[float, Dict]]:
    session = await get_http_session()
    best: Optional[Tuple[float, Dict]] = None

    # 1. Fast direct search via saavn.sumit.co (includes CDN downloadUrl array)
    for q in queries[:3]:
        try:
            async with session.get(
                f"{_JIOSAAVN_SUMIT_API}/api/search/songs",
                params={"query": q, "limit": "6"},
                timeout=aiohttp.ClientTimeout(total=8),
            ) as resp:
                if resp.status != 200:
                    continue
                payload = await resp.json(content_type=None)
        except Exception:
            continue

        songs = ((payload.get("data") or {}).get("results") if isinstance(payload, dict) else None)
        if not isinstance(songs, list):
            continue

        for song in songs[:6]:
            if not isinstance(song, dict):
                continue
            dl_urls = song.get("downloadUrl") or []
            last_item = dl_urls[-1] if isinstance(dl_urls, list) and dl_urls else None
            best_dl = last_item.get("url") if isinstance(last_item, dict) else None
            if not best_dl:
                continue
            try:
                dur = int(song.get("duration") or 0)
            except (ValueError, TypeError):
                dur = 0
            title = html.unescape(str(song.get("name") or ""))
            artists_raw = song.get("artists")
            artists_obj = (artists_raw.get("primary") or []) if isinstance(artists_raw, dict) else []
            artist = ", ".join(
                html.unescape(str(a.get("name") or ""))
                for a in (artists_obj[:3] if isinstance(artists_obj, list) else ())
                if isinstance(a, dict)
            )
            sc = _score_track_candidate(q, raw_title, title, dur, artist)
            if best is None or sc > best[0]:
                best = (sc, {"url": str(best_dl), "ext": "m4a", "headers": _JIOSAAVN_HEADERS, "source": "JioSaavn"})

        if best and best[0] >= 2.0:
            return best

    if best is not None and best[0] >= 0.0:
        return best

    # 2. Backup: official www.jiosaavn.com search -> generateAuthToken for top match
    best_id: Optional[Tuple[float, str]] = None
    for q in queries[:2]:
        try:
            async with session.get(
                _JIOSAAVN_OFFICIAL_API,
                params={
                    "__call": "search.getResults",
                    "_format": "json",
                    "_marker": "0",
                    "cc": "in",
                    "q": q,
                },
                headers=_JIOSAAVN_HEADERS,
                timeout=aiohttp.ClientTimeout(total=8),
            ) as resp:
                if resp.status != 200:
                    continue
                payload = await resp.json(content_type=None)
        except Exception:
            continue

        songs = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(songs, list):
            continue
        for song in songs[:6]:
            if not isinstance(song, dict) or not song.get("id"):
                continue
            title = html.unescape(str(song.get("song") or song.get("title") or ""))
            artist = html.unescape(str(song.get("primary_artists") or song.get("singers") or ""))
            # search.getResults omits duration on light results; use 180s neutral fallback so scorer stays fair
            sc = _score_track_candidate(q, raw_title, title, 180, artist)
            if best_id is None or sc > best_id[0]:
                best_id = (sc, str(song["id"]))
        if best_id and best_id[0] >= 2.0:
            break

    if best_id and best_id[0] >= 0.0:
        if auth_url := await _resolve_jiosaavn_official_url(session, best_id[1]):
            return best_id[0], {"url": auth_url, "ext": "m4a", "headers": _JIOSAAVN_HEADERS, "source": "JioSaavn-Official"}

    return None


async def _download_jiosaavn_track(vid: str, track: Dict) -> Optional[str]:
    return await _download_http_audio(
        vid,
        str(track.get("ext") or "m4a"),
        str(track.get("url") or ""),
        headers=track.get("headers"),
    )


def _is_sc_full_track(entry: Dict) -> bool:
    if not isinstance(entry, dict) or not entry.get("webpage_url"):
        return False
    try:
        dur = int(entry.get("duration") or 0)
    except (ValueError, TypeError):
        dur = 0
    if dur <= 35:
        return False
    formats = entry.get("formats") or []
    if not formats:
        return True
    return any(
        "preview" not in str(f.get("format_id", "")).lower()
        and "/preview/" not in str(f.get("url", ""))
        for f in formats
    )


def _soundcloud_fallback_sync(vid: str, queries: List[str], raw_title: str) -> Optional[str]:
    search_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": False,
        "extract_flat": False,
        "ignoreerrors": True,
        "socket_timeout": 12,
    }
    from yt_dlp import YoutubeDL

    best: Optional[Tuple[float, str]] = None

    for q in queries[:2]:
        try:
            with YoutubeDL(search_opts) as ydl:
                res = ydl.extract_info(f"scsearch5:{q}", download=False)
        except Exception:
            continue
        entries = (res or {}).get("entries") or []
        for entry in entries:
            if not _is_sc_full_track(entry):
                continue
            try:
                dur = int(entry.get("duration") or 0)
            except (ValueError, TypeError):
                dur = 0
            sc = _score_track_candidate(
                q,
                raw_title,
                str(entry.get("title") or ""),
                dur,
                str(entry.get("uploader") or ""),
            )
            if best is None or sc > best[0]:
                best = (sc, str(entry["webpage_url"]))
        if best and best[0] >= 2.0:
            break

    if not best or best[0] < 0.0:
        return None

    dl_opts = get_ytdlp_base_opts()
    dl_opts.pop("cookiefile", None)
    safe_target_url = best[1]
    from AnnieXMedia.core.security import _resolve_safe_host

    ok_sc, _, _ = _resolve_safe_host(safe_target_url)
    if not ok_sc:
        return None
    work_dir = os.path.join(DOWNLOAD_DIR, f".tmp_sc_{uuid.uuid4().hex[:8]}")
    os.makedirs(work_dir, exist_ok=True)
    dl_opts["outtmpl"] = f"{work_dir}/{vid}.%(ext)s"
    dl_opts["format"] = "bestaudio/best"
    tmp_dest = None
    try:
        with YoutubeDL(dl_opts) as ydl:
            info = ydl.extract_info(safe_target_url, download=True)
            src_path = get_final_path_from_info(info, vid_override=vid, search_dir=work_dir)
            if not src_path:
                return None
            ext = sanitize_ext(os.path.splitext(src_path)[1].lstrip(".") or "mp3")
            safe_dest = safe_path_under(DOWNLOAD_DIR, f"{vid}.{ext}")
            safe_tmp = safe_path_under(DOWNLOAD_DIR, f".tmp.{vid}.{uuid.uuid4().hex[:6]}.{ext}")
            if safe_dest is None or safe_tmp is None:
                return None
            tmp_dest = str(safe_tmp)
            shutil.move(src_path, tmp_dest)
            os.replace(tmp_dest, str(safe_dest))
            tmp_dest = None
            return str(safe_dest)
    except Exception as e:
        LOGGER.warning(f"SoundCloud fallback download error for {vid}: {e}")
        return None
    finally:
        if tmp_dest and os.path.exists(tmp_dest):
            with contextlib.suppress(OSError):
                os.remove(tmp_dest)
        shutil.rmtree(work_dir, ignore_errors=True)


def _dailymotion_fallback_sync(
    vid: str, queries: List[str], raw_title: str, media_type: str = "video"
) -> Optional[str]:
    search_opts = {
        "quiet": True,
        "no_warnings": True,
        "playlistend": 3,
        "ignoreerrors": True,
        "socket_timeout": 12,
    }
    from yt_dlp import YoutubeDL

    best: Optional[Tuple[float, str]] = None

    for q in queries[:2]:
        search_url = f"https://www.dailymotion.com/search/{quote(q)}/videos"
        try:
            with YoutubeDL(search_opts) as ydl:
                res = ydl.extract_info(search_url, download=False)
        except Exception:
            continue
        entries = (res or {}).get("entries") or []
        for entry in entries:
            if not isinstance(entry, dict) or not (entry.get("webpage_url") or entry.get("url")):
                continue
            try:
                dur = int(entry.get("duration") or 0)
            except (ValueError, TypeError):
                dur = 0
            sc = _score_track_candidate(q, raw_title, str(entry.get("title") or ""), dur)
            if best is None or sc > best[0]:
                best = (sc, str(entry.get("webpage_url") or entry.get("url")))
        if best and best[0] >= 1.5:
            break

    if not best or best[0] < 0.0:
        return None

    dl_opts = get_ytdlp_base_opts()
    dl_opts.pop("cookiefile", None)
    vid_tag = f"{vid}.v" if media_type == "video" else vid
    safe_target_url = best[1]
    from AnnieXMedia.core.security import _resolve_safe_host

    ok_dm, _, _ = _resolve_safe_host(safe_target_url)
    if not ok_dm:
        return None
    work_dir = os.path.join(DOWNLOAD_DIR, f".tmp_dm_{uuid.uuid4().hex[:8]}")
    os.makedirs(work_dir, exist_ok=True)
    dl_opts["outtmpl"] = f"{work_dir}/{vid_tag}.%(ext)s"
    dl_opts["format"] = (
        "bestaudio/best"
        if media_type == "audio"
        else "best[height<=?720][width<=?1280]/bestvideo[height<=?720]+bestaudio/best"
    )
    tmp_dest = None
    try:
        with YoutubeDL(dl_opts) as ydl:
            info = ydl.extract_info(safe_target_url, download=True)
            src_path = get_final_path_from_info(info, vid_override=vid_tag, search_dir=work_dir)
            if not src_path:
                return None
            ext = sanitize_ext(os.path.splitext(src_path)[1].lstrip(".") or ("mp4" if media_type == "video" else "m4a"))
            safe_dest = safe_path_under(DOWNLOAD_DIR, f"{vid_tag}.{ext}")
            safe_tmp = safe_path_under(DOWNLOAD_DIR, f".tmp.{vid_tag}.{uuid.uuid4().hex[:6]}.{ext}")
            if safe_dest is None or safe_tmp is None:
                return None
            tmp_dest = str(safe_tmp)
            shutil.move(src_path, tmp_dest)
            os.replace(tmp_dest, str(safe_dest))
            tmp_dest = None
            return str(safe_dest)
    except Exception as e:
        LOGGER.warning(f"Dailymotion {media_type} fallback error for {vid}: {e}")
        return None
    finally:
        if tmp_dest and os.path.exists(tmp_dest):
            with contextlib.suppress(OSError):
                os.remove(tmp_dest)
        shutil.rmtree(work_dir, ignore_errors=True)


async def _fallback_download_audio(vid: str, title: str) -> Optional[Tuple[str, str]]:
    queries = _build_search_queries(title)
    if not queries or not vid:
        return None

    # Search JioSaavn and Audius concurrently for lowest latency
    jio_res, aud_res = await asyncio.gather(
        _search_jiosaavn_best(queries, title),
        _search_audius_best(queries, title),
        return_exceptions=True,
    )
    jio_best = jio_res if isinstance(jio_res, tuple) else None
    audius_best = aud_res if isinstance(aud_res, tuple) else None

    # Rank strong candidates (prefer JioSaavn slightly when tied due to 320kbps AAC quality)
    ranked: List[Tuple[float, float, str, Dict]] = []
    if jio_best:
        ranked.append((jio_best[0] + 0.35, jio_best[0], str(jio_best[1].get("source") or "JioSaavn"), jio_best[1]))
    if audius_best:
        ranked.append((audius_best[0], audius_best[0], "Audius", audius_best[1]))
    ranked.sort(key=lambda item: item[0], reverse=True)

    for _, raw_score, source_label, cand in ranked:
        if raw_score < 0.0:
            continue
        downloader = _download_jiosaavn_track if source_label.startswith("JioSaavn") else _download_audius_track
        if path := await downloader(vid, cand):
            return path, source_label

    sc_path = await run_sync_with_semaphore(_soundcloud_fallback_sync, vid, queries, title)
    if sc_path:
        return sc_path, "SoundCloud-Search"

    dm_path = await run_sync_with_semaphore(_dailymotion_fallback_sync, vid, queries, title, "audio")
    if dm_path:
        return dm_path, "Dailymotion-Audio"

    return None


def download_with_ytdlp_sync(link: str, fmt: str, media_type: str = "audio", cache_id: str = "") -> Optional[str]:
    base_opts = get_ytdlp_base_opts()
    is_yt = bool(re.match(r"^https?://(?:[\w-]+\.)?(?:youtube\.com|youtu\.be)/", link.lower()))
    if not is_yt:
        base_opts.pop("cookiefile", None)
    has_cookies = "cookiefile" in base_opts
    client_profiles = ([None, ["web", "tv"]] if has_cookies else [None, ["android_vr"]]) if is_yt else [None]
    os.makedirs(CACHE_DIR, exist_ok=True)
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    work_dir = tempfile.mkdtemp(dir=CACHE_DIR, prefix="ytdl_")
    from yt_dlp import YoutubeDL

    last_err: Optional[Exception] = None
    saw_yt_bot_block = False
    try:
        for players in client_profiles:
            opts = dict(base_opts)
            opts["format"] = fmt
            opts["outtmpl"] = f"{work_dir}/%(id)s.%(ext)s"
            if players and is_yt:
                opts["extractor_args"] = {"youtube": {"player_client": players}}
            try:
                with YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(link, download=True)
                    src_path = get_final_path_from_info(info, search_dir=work_dir)
                    if src_path:
                        raw_info_id = sanitize_id_token(
                            str((info.get("id") if isinstance(info, dict) else "") or ""),
                            max_len=48,
                        )
                        vid_id = (
                            extract_video_id(link)
                            or cache_id
                            or raw_info_id
                            or hashlib.sha256(link.encode("utf-8", "ignore")).hexdigest()[:16]
                        )
                        ext = sanitize_ext(
                            os.path.splitext(src_path)[1].lstrip(".")
                            or ("mp4" if media_type == "video" else "webm")
                        )
                        suffix = ".v" if media_type == "video" else ""
                        safe_dest = safe_path_under(DOWNLOAD_DIR, f"{vid_id}{suffix}.{ext}")
                        safe_tmp = safe_path_under(DOWNLOAD_DIR, f".tmp.{vid_id}.{uuid.uuid4().hex[:6]}.{ext}")
                        if safe_dest is None or safe_tmp is None:
                            return None
                        dest_path = str(safe_dest)
                        if os.path.exists(dest_path) and os.path.getsize(dest_path) >= 2048:
                            return dest_path
                        tmp_dest = str(safe_tmp)
                        try:
                            shutil.move(src_path, tmp_dest)
                            if os.path.exists(dest_path) and os.path.getsize(dest_path) >= 2048:
                                return dest_path
                            os.replace(tmp_dest, dest_path)
                            tmp_dest = None
                            return dest_path
                        finally:
                            if tmp_dest and os.path.exists(tmp_dest):
                                with contextlib.suppress(OSError):
                                    os.remove(tmp_dest)
            except Exception as e:
                last_err = e
                err_low = str(e).lower()
                if is_yt and (
                    "sign in" in err_low
                    or "not a bot" in err_low
                    or "confirm you" in err_low
                    or "cookies" in err_low
                    or "http error 403" in err_low
                    or "http error 429" in err_low
                ):
                    saw_yt_bot_block = True
                    # If no cookies exist, still let subsequent cookie-less profiles (e.g. android_vr) try once

        if saw_yt_bot_block:
            note_yt_bot_block()
        if last_err is not None:
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.self_heal import report_and_heal_error

                report_and_heal_error(last_err, source="downloader.yt_dlp")

        LOGGER.warning(
            f"yt-dlp download error for {link}: {last_err or 'no downloadable format found'}"
        )
        return None
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


async def run_with_semaphore(coro):
    async with SEM:
        return await coro


async def run_sync_with_semaphore(func, *args):
    async with SEM:
        return await asyncio.wait_for(asyncio.to_thread(func, *args), timeout=180.0)


async def deduplicate_download(key: str, runner):
    existing_fut: Optional[asyncio.Future] = None
    async with _inflight_lock:
        if key in _inflight:
            existing_fut = _inflight[key]
        else:
            fut = asyncio.get_running_loop().create_future()
            _inflight[key] = fut

    if existing_fut is not None:
        try:
            return await asyncio.shield(existing_fut)
        except asyncio.CancelledError:
            raise
        except Exception:
            return None

    try:
        result = await runner()
        if not fut.done():
            fut.set_result(result)
        return result
    except asyncio.CancelledError:
        if not fut.done():
            fut.set_result(None)
        raise
    except Exception:
        if not fut.done():
            fut.set_result(None)
        return None
    finally:
        async with _inflight_lock:
            _inflight.pop(key, None)


async def race_ytdlp_and_api(yt_task, api_task, title: str):
    pending = {yt_task, api_task}
    try:
        done, pending = await asyncio.wait(
            {yt_task, api_task}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in done:
            try:
                result = task.result()
                if result and os.path.exists(result):
                    source = "yt-dlp" if task is yt_task else "API"
                    log_download_source(title, source)
                    return result
            except Exception:
                pass
        for task in list(pending):
            pending.discard(task)
            try:
                result = await task
                if result and os.path.exists(result):
                    source = "yt-dlp" if task is yt_task else "API"
                    log_download_source(title, source)
                    return result
            except (asyncio.CancelledError, Exception):
                pass
        return None
    finally:
        for p in pending:
            if not p.done():
                p.cancel()
                with contextlib.suppress(asyncio.CancelledError, asyncio.TimeoutError, Exception):
                    await asyncio.wait_for(p, timeout=0.5)


async def _download_with_fallback(
    link: str,
    fmt: str,
    media_type: str,
    vid: str,
    title: str,
    api_coro_or_factory,
    cache_id: str = "",
) -> Optional[str]:
    is_yt = bool(vid)
    skip_yt = (
        is_yt
        and media_type == "audio"
        and bool(title)
        and get_yt_bot_cooldown_sec() > 0
    )

    def _spawn_api_coro():
        if api_coro_or_factory is None:
            return None
        return api_coro_or_factory() if callable(api_coro_or_factory) else api_coro_or_factory

    result: Optional[str] = None
    if skip_yt:
        api_coro = _spawn_api_coro()
        if api_coro is not None:
            try:
                api_res = await api_coro
                if api_res and os.path.exists(api_res):
                    log_download_source(title or "Unknown", "API")
                    return api_res
            except Exception:
                pass
    else:
        ytdlp_task = asyncio.create_task(
            run_sync_with_semaphore(download_with_ytdlp_sync, link, fmt, media_type, cache_id)
        )
        api_coro = _spawn_api_coro()
        api_task = asyncio.create_task(api_coro) if api_coro is not None else None
        if api_task:
            result = await race_ytdlp_and_api(ytdlp_task, api_task, title or "Unknown")
        else:
            try:
                result = await ytdlp_task
            except Exception:
                result = None
            if result and title:
                log_download_source(title, "yt-dlp")

    if result:
        return result

    if vid and title:
        if media_type == "audio":
            # Tier 2.5: Try an alternative YouTube audio/lyrics upload only when YouTube is not bot-blocking us
            clean_q = _strip_noise(title)
            if clean_q and get_yt_bot_cooldown_sec() == 0:
                try:
                    from youtubesearchpython.aio import VideosSearch

                    alt_data = await asyncio.wait_for(
                        VideosSearch(f"{clean_q} audio lyrics", limit=3).next(),
                        timeout=8.0,
                    )
                    for item in (alt_data or {}).get("result") or []:
                        alt_vid = str(item.get("id") or "").strip()
                        if alt_vid and alt_vid != vid and YOUTUBE_ID_RE.match(alt_vid):
                            alt_path = await run_sync_with_semaphore(
                                download_with_ytdlp_sync,
                                f"https://www.youtube.com/watch?v={alt_vid}",
                                fmt,
                                media_type,
                            )
                            if alt_path:
                                log_download_source(title, "YouTube-Alt")
                                _record_waterfall_rescue("YouTube-Alt")
                                return alt_path
                except Exception:
                    pass

            fb = await _fallback_download_audio(vid, title)
            if fb:
                fb_path, fb_source = fb
                log_download_source(title, fb_source)
                _record_waterfall_rescue(fb_source)
                return fb_path
        elif media_type == "video":
            queries = _build_search_queries(title)
            if queries:
                dm_path = await run_sync_with_semaphore(_dailymotion_fallback_sync, vid, queries, title, "video")
                if dm_path:
                    log_download_source(title, "Dailymotion-Search")
                    _record_waterfall_rescue("Dailymotion-Video")
                    return dm_path
    return None


async def yt_dlp_download(link: str, type: str, title: str = "", cache_id: str = "") -> Optional[str]:
    if not link:
        return None
    vid = extract_video_id(link)
    if cached := await asyncio.to_thread(find_cached_file, vid or cache_id, media_type=type):
        if title:
            LOGGER.info(f"Track '{title}' - Served from cache")
        return cached
    if not await is_safe_http_url(link):
        return None

    dedup_id = vid or cache_id or hashlib.sha256(link.encode("utf-8", "ignore")).hexdigest()[:16]
    if type == "audio":
        res = await deduplicate_download(
            f"audio:{dedup_id}",
            lambda: _download_with_fallback(
                link,
                "bestaudio[ext=webm][acodec=opus]/bestaudio/best",
                "audio",
                vid,
                title,
                lambda: api_download_audio(link) if USE_AUDIO_API else None,
                cache_id=cache_id,
            ),
        )
        if res and not vid and cache_id:
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.track_cache import is_valid_cache_id, schedule_cache_upload

                if is_valid_cache_id(cache_id):
                    schedule_cache_upload(cache_id, res, title=title, is_video=False)
        return res

    if type == "video":
        res = await deduplicate_download(
            f"video:{dedup_id}",
            lambda: _download_with_fallback(
                link,
                "(bestvideo[height<=?720][width<=?1280][ext=mp4]/bestvideo[height<=?720])+(bestaudio[ext=m4a]/bestaudio)/best[height<=?720]/best",
                "video",
                vid,
                title,
                lambda: api_download_video(link) if USE_VIDEO_API else None,
                cache_id=cache_id,
            ),
        )
        if res and not vid and cache_id:
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.track_cache import is_valid_cache_id, schedule_cache_upload

                if is_valid_cache_id(cache_id):
                    schedule_cache_upload(cache_id, res, title=title, is_video=True)
        return res

    return None
