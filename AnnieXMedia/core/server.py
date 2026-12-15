# Authored By Certified Coders © 2025
import asyncio
import contextlib
import gzip
import hashlib
import ipaddress
import json
import os
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

try:
    from AnnieXMedia.logging import LOGGER
    log = LOGGER("AnnieXMedia.Server")
except Exception:
    import logging
    log = logging.getLogger("AnnieXMedia.Server")

_start_time = time.time()
_server = None
_WEB_DIR = Path(__file__).resolve().parent.parent / "assets" / "web"
_ASSET_CACHE: Dict[str, Tuple[bytes, bytes, str]] = {}
_MAX_BODY_BYTES = 65536
_CONN_SEM: Optional[asyncio.Semaphore] = None
_ACTIVE_CONNS = 0
_MAX_CONNS = 160
_SSE_CLIENTS = 0
_MAX_SSE_CLIENTS = 16
_SSE_PER_IP: Dict[str, int] = {}
_MAX_SSE_PER_IP = 4


def _detect_build_tag() -> str:
    for key in ("KOYEB_GIT_SHA", "GIT_SHA", "RENDER_GIT_COMMIT", "RAILWAY_GIT_COMMIT_SHA"):
        val = (os.getenv(key) or "").strip()
        if val:
            return val[:8]
    with contextlib.suppress(OSError):
        head_p = Path(__file__).resolve().parent.parent.parent / ".git" / "HEAD"
        if head_p.is_file():
            head = head_p.read_text(encoding="utf-8", errors="ignore").strip()
            if head.startswith("ref: "):
                ref_p = head_p.parent / head[5:].strip()
                if ref_p.is_file():
                    return ref_p.read_text(encoding="utf-8", errors="ignore").strip()[:8]
            elif head:
                return head[:8]
    dep = (os.getenv("KOYEB_DEPLOYMENT_ID") or "").strip()
    return dep[:8] if dep else "unknown"


_BUILD_TAG = _detect_build_tag()


def _load_web_asset(filename: str) -> Optional[Tuple[bytes, bytes, str]]:
    cached = _ASSET_CACHE.get(filename)
    if cached is not None:
        return cached
    asset = (_WEB_DIR / filename).resolve()
    if asset.parent != _WEB_DIR.resolve() or not asset.is_file():
        return None
    try:
        data = asset.read_bytes()
        gz = gzip.compress(data, compresslevel=6)
        etag = f'W/"{hashlib.sha256(data).hexdigest()[:16]}"'
        entry = (data, gz, etag)
        _ASSET_CACHE[filename] = entry
        return entry
    except OSError:
        return None


async def _load_web_asset_async(filename: str) -> Optional[Tuple[bytes, bytes, str]]:
    cached = _ASSET_CACHE.get(filename)
    if cached is not None:
        return cached
    return await asyncio.to_thread(_load_web_asset, filename)

_STATUS_MAP = {
    200: "200 OK",
    304: "304 Not Modified",
    400: "400 Bad Request",
    401: "401 Unauthorized",
    403: "403 Forbidden",
    404: "404 Not Found",
    405: "405 Method Not Allowed",
    413: "413 Payload Too Large",
    429: "429 Too Many Requests",
    500: "500 Internal Server Error",
    501: "501 Not Implemented",
    502: "502 Bad Gateway",
    503: "503 Service Unavailable",
}


async def _read_http_request(
    reader: asyncio.StreamReader,
) -> Optional[Tuple[str, str, str, Dict[str, str], bytes]]:
    try:
        line = await asyncio.wait_for(reader.readline(), timeout=5.0)
    except (asyncio.TimeoutError, asyncio.LimitOverrunError, ValueError):
        return None
    if not line:
        return None

    parts = line.decode("utf-8", errors="ignore").strip().split()
    if len(parts) < 2:
        return None
    method = parts[0].upper()
    raw_target = parts[1]
    if "?" in raw_target:
        path, query_str = raw_target.split("?", 1)
    else:
        path, query_str = raw_target, ""

    headers: Dict[str, str] = {}
    deadline = asyncio.get_running_loop().time() + 8.0
    for _ in range(64):
        rem = max(0.1, deadline - asyncio.get_running_loop().time())
        try:
            header_line = await asyncio.wait_for(reader.readline(), timeout=min(2.0, rem))
        except (asyncio.TimeoutError, asyncio.LimitOverrunError, ValueError):
            return None
        if not header_line or header_line in (b"\r\n", b"\n", b""):
            break
        decoded = header_line.decode("utf-8", errors="ignore").strip()
        if ":" in decoded:
            k, v = decoded.split(":", 1)
            kl = k.strip().lower()
            vl = v.strip()
            headers[kl] = f"{headers[kl]}, {vl}" if kl in headers else vl

    if "transfer-encoding" in headers:
        return method, "__CHUNKED_UNSUPPORTED__", query_str, headers, b""

    body = b""
    if "content-length" in headers:
        raw_cl = headers["content-length"]
        if "," in raw_cl:
            return method, "__BAD_REQUEST__", query_str, headers, b""
        try:
            content_len = int(raw_cl)
        except ValueError:
            content_len = -1
        if content_len < 0:
            return method, "__BAD_REQUEST__", query_str, headers, b""
        if content_len > _MAX_BODY_BYTES:
            return method, "__TOO_LARGE__", query_str, headers, b""
        if content_len > 0:
            try:
                body = await asyncio.wait_for(reader.readexactly(content_len), timeout=5.0)
            except (asyncio.TimeoutError, asyncio.IncompleteReadError):
                return None

    return method, path, query_str, headers, body


_HTML_CSP = (
    "default-src 'self' https:; "
    "script-src 'self' 'unsafe-inline' https://telegram.org; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' https: data:; "
    "connect-src 'self'; "
    "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org; "
    "object-src 'none'; "
    "base-uri 'self'"
)


def _send_response_bytes(
    status_code: int,
    content_type: str,
    body: bytes,
    method: str = "GET",
    *,
    extra_headers: str = "",
    cache_control: str = "no-store",
) -> bytes:
    status_text = _STATUS_MAP.get(status_code, f"{status_code} OK")
    csp = _HTML_CSP if "text/html" in content_type else "default-src 'none'"
    headers = (
        f"HTTP/1.1 {status_text}\r\n"
        f"Content-Type: {content_type}\r\n"
        "X-Content-Type-Options: nosniff\r\n"
        "Referrer-Policy: no-referrer\r\n"
        "Permissions-Policy: camera=(), microphone=(), geolocation=()\r\n"
        f"Content-Security-Policy: {csp}\r\n"
        f"Cache-Control: {cache_control}\r\n"
        f"{extra_headers}"
        "Connection: close\r\n"
        f"Content-Length: {len(body)}\r\n\r\n"
    ).encode("utf-8")
    return headers if method == "HEAD" else headers + body


def _serve_asset_response(asset_tuple: Tuple[bytes, bytes, str], headers: Dict[str, str], method: str) -> bytes:
    raw, gz, etag = asset_tuple
    inm = headers.get("if-none-match", "")
    if inm:
        strong_tag = etag[2:] if etag.startswith("W/") else etag
        tags = {t.strip() for t in inm.split(",") if t.strip()}
        if "*" in tags or etag in tags or strong_tag in tags or f"W/{strong_tag}" in tags:
            return _send_response_bytes(
                304,
                "text/html; charset=utf-8",
                b"",
                "HEAD",
                extra_headers=f"ETag: {etag}\r\nVary: Accept-Encoding\r\n",
                cache_control="no-cache",
            )
    accepts_gz = "gzip" in headers.get("accept-encoding", "").lower()
    body = gz if accepts_gz else raw
    enc_hdr = "Content-Encoding: gzip\r\n" if accepts_gz else ""
    return _send_response_bytes(
        200,
        "text/html; charset=utf-8",
        body,
        method,
        extra_headers=f"{enc_hdr}ETag: {etag}\r\nVary: Accept-Encoding\r\n",
        cache_control="no-cache",
    )


async def _stream_sse_events(writer: asyncio.StreamWriter, headers: Dict[str, str], query_str: str) -> None:
    """Stream Server-Sent Events of playback overview diffs to Mini App clients."""
    global _SSE_CLIENTS
    from AnnieXMedia.core.webapp_api import build_sse_overview_snapshot

    client_ip = str(headers.get("x-client-ip") or "unknown")
    if _SSE_CLIENTS >= _MAX_SSE_CLIENTS or _SSE_PER_IP.get(client_ip, 0) >= _MAX_SSE_PER_IP:
        writer.write(_send_response_bytes(429, "application/json; charset=utf-8", b'{"error":"Too many live streams"}\n'))
        await asyncio.wait_for(writer.drain(), timeout=3.0)
        return

    first = await build_sse_overview_snapshot(headers, query_str)
    if first is None:
        writer.write(_send_response_bytes(401, "application/json; charset=utf-8", b'{"error":"Unauthorized"}\n'))
        await asyncio.wait_for(writer.drain(), timeout=3.0)
        return

    _SSE_CLIENTS += 1
    _SSE_PER_IP[client_ip] = _SSE_PER_IP.get(client_ip, 0) + 1
    try:
        hdr = (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: text/event-stream; charset=utf-8\r\n"
            "Cache-Control: no-cache\r\n"
            "X-Accel-Buffering: no\r\n"
            "X-Content-Type-Options: nosniff\r\n"
            "Connection: close\r\n\r\n"
        ).encode("utf-8")
        writer.write(hdr)

        last_digest = ""
        snap = first
        for tick in range(90):
            if writer.is_closing():
                break
            if tick > 0:
                await asyncio.sleep(2.5)
                if writer.is_closing():
                    break
                snap = await build_sse_overview_snapshot(headers, query_str)
                if snap is None:
                    break
            digest_src = snap
            digest = ""
            if digest_src is not None:
                stats_part = digest_src.get("stats")
                if isinstance(stats_part, dict) and "uptime_sec" in stats_part:
                    stats_clean = {k: v for k, v in stats_part.items() if k != "uptime_sec"}
                    hash_obj = {**digest_src, "stats": stats_clean}
                else:
                    hash_obj = digest_src
                digest_raw = json.dumps(hash_obj, ensure_ascii=False, separators=(",", ":"))
                digest = hashlib.sha1(digest_raw.encode("utf-8", errors="ignore")).hexdigest()
            raw_json = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
            if digest != last_digest:
                last_digest = digest
                writer.write(f"event: overview\ndata: {raw_json}\n\n".encode("utf-8"))
                await asyncio.wait_for(writer.drain(), timeout=5.0)
            elif tick % 8 == 0:
                writer.write(b": keepalive\n\n")
                await asyncio.wait_for(writer.drain(), timeout=5.0)
    except (asyncio.CancelledError, OSError, asyncio.TimeoutError):
        pass
    finally:
        _SSE_CLIENTS = max(0, _SSE_CLIENTS - 1)
        cur_ip_cnt = _SSE_PER_IP.get(client_ip, 0)
        if cur_ip_cnt <= 1:
            _SSE_PER_IP.pop(client_ip, None)
        else:
            _SSE_PER_IP[client_ip] = cur_ip_cnt - 1


async def _handle_request(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    global _ACTIVE_CONNS
    if _ACTIVE_CONNS >= _MAX_CONNS:
        try:
            writer.write(_send_response_bytes(503, "application/json; charset=utf-8", b'{"error":"Server busy"}\n'))
            await asyncio.wait_for(writer.drain(), timeout=1.0)
        except Exception:
            pass
        try:
            writer.close()
        except Exception:
            pass
        return
    _ACTIVE_CONNS += 1
    try:
        await _handle_request_inner(reader, writer)
    finally:
        _ACTIVE_CONNS = max(0, _ACTIVE_CONNS - 1)


async def _handle_request_inner(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        parsed = await _read_http_request(reader)
        if not parsed:
            return
        method, path, query_str, headers, body_bytes = parsed
        headers.pop("x-client-ip", None)
        peer = writer.get_extra_info("peername")
        if isinstance(peer, tuple) and peer:
            peer_ip = str(peer[0])
            client_ip = peer_ip
            with contextlib.suppress(ValueError):
                ip_obj = ipaddress.ip_address(peer_ip)
                if ip_obj.is_private or ip_obj.is_loopback:
                    xff = headers.get("x-forwarded-for", "")
                    if xff:
                        cand = xff.split(",")[-1].strip()
                        if cand:
                            ipaddress.ip_address(cand)
                            client_ip = cand
            headers["x-client-ip"] = client_ip

        if path == "__CHUNKED_UNSUPPORTED__":
            resp = _send_response_bytes(
                501, "application/json; charset=utf-8", b'{"error":"Chunked transfer encoding not supported"}\n', method
            )
        elif path == "__BAD_REQUEST__":
            resp = _send_response_bytes(
                400, "application/json; charset=utf-8", b'{"error":"Bad request"}\n', method
            )
        elif path == "__TOO_LARGE__":
            resp = _send_response_bytes(
                413, "application/json; charset=utf-8", b'{"error":"Payload too large"}\n', method
            )
        elif method not in ("GET", "HEAD", "POST"):
            resp = _send_response_bytes(
                405, "application/json; charset=utf-8", b'{"error":"Method not allowed"}\n', method
            )
        elif path == "/alive":
            resp = _send_response_bytes(200, "application/json; charset=utf-8", b'{"status":"ok"}\n', method)
        elif path in ("/health", "/ping", "/status"):
            from AnnieXMedia.core.self_heal import get_health_snapshot

            snap = get_health_snapshot()
            active_calls = 0
            with contextlib.suppress(Exception):
                from AnnieXMedia.core.call import StreamController

                active_calls = len(StreamController.active_calls)
            payload = {
                "status": "ok",
                "service": "AnnieXMusic",
                "build": _BUILD_TAG,
                "uptime": f"{int(time.time() - _start_time)}s",
                "db_ok": snap["db_ok"],
                "bot_connected": snap["bot_connected"],
                "assistants_online": snap["assistants_online"],
                "active_calls": active_calls,
                "recoveries": snap["recoveries"],
            }
            body = (json.dumps(payload) + "\n").encode("utf-8")
            resp = _send_response_bytes(200, "application/json; charset=utf-8", body, method)
        elif path == "/app":
            sem = _CONN_SEM if _CONN_SEM is not None else contextlib.nullcontext()
            async with sem:
                asset = await _load_web_asset_async("app.html")
                if asset is None:
                    resp = _send_response_bytes(404, "text/plain; charset=utf-8", b"Mini App not found", method)
                else:
                    resp = _serve_asset_response(asset, headers, method)
        elif path == "/game":
            sem = _CONN_SEM if _CONN_SEM is not None else contextlib.nullcontext()
            async with sem:
                asset = await _load_web_asset_async("game.html")
                if asset is None:
                    resp = _send_response_bytes(404, "text/plain; charset=utf-8", b"Game not found", method)
                else:
                    resp = _serve_asset_response(asset, headers, method)
        elif path == "/api/events" and method == "GET":
            await _stream_sse_events(writer, headers, query_str)
            return
        elif path.startswith("/api/"):
            from AnnieXMedia.core.webapp_api import handle_api_request

            sem = _CONN_SEM if _CONN_SEM is not None else contextlib.nullcontext()
            async with sem:
                try:
                    code, payload = await handle_api_request(method, path, query_str, headers, body_bytes)
                except Exception as api_exc:
                    with contextlib.suppress(Exception):
                        from AnnieXMedia.core.self_heal import report_and_heal_error
                        from AnnieXMedia.core.security import redact_secrets

                        log.warning(f"API handler error on {path}: {redact_secrets(str(api_exc))[:220]}")
                        report_and_heal_error(api_exc, source=f"api:{path}")
                    code, payload = 500, {"error": "Internal server error."}
                body = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
                resp = _send_response_bytes(code, "application/json; charset=utf-8", body, method)
        elif path == "/":
            uptime = int(time.time() - _start_time)
            html = (
                "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>AnnieXMusic</title>"
                "<style>"
                "*{box-sizing:border-box}"
                "body{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;"
                "background:radial-gradient(circle at 15% 15%,rgba(255,77,148,.20),transparent 46%),"
                "radial-gradient(circle at 85% 20%,rgba(0,245,212,.16),transparent 44%),"
                "radial-gradient(circle at 50% 95%,rgba(255,184,77,.12),transparent 48%),#07060d;"
                "color:#f5f3ff;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:18px;}"
                ".card{background:rgba(17,14,28,.86);backdrop-filter:blur(18px);-webkit-backdrop-filter:blur(18px);"
                "padding:2.3rem 2rem;border-radius:24px;border:1px solid rgba(255,77,148,.24);"
                "text-align:center;max-width:460px;width:100%;"
                "box-shadow:0 24px 60px rgba(0,0,0,.62),0 0 40px rgba(255,77,148,.12);}"
                "h1{margin:0 0 .65rem;font-size:1.75rem;font-weight:800;letter-spacing:-.02em;"
                "background:linear-gradient(135deg,#ff4d94 0%,#ffb84d 52%,#00f5d4 100%);"
                "-webkit-background-clip:text;background-clip:text;color:transparent;}"
                ".badge{display:inline-flex;align-items:center;gap:6px;background:rgba(0,245,212,.14);"
                "color:#00f5d4;border:1px solid rgba(0,245,212,.35);padding:5px 14px;border-radius:999px;"
                "font-size:.8rem;font-weight:700;margin-bottom:1.1rem;}"
                "p{margin:.42rem 0;color:#b4acd4;font-size:.94rem;}"
                "strong{color:#f5f3ff;}"
                ".btns{display:flex;gap:10px;justify-content:center;margin-top:1.5rem;flex-wrap:wrap;}"
                ".btn{display:inline-block;padding:11px 20px;border-radius:14px;text-decoration:none;"
                "font-weight:700;font-size:.92rem;color:#fff;"
                "background:linear-gradient(135deg,#ff4d94,#ff7a59);"
                "box-shadow:0 8px 24px rgba(255,77,148,.32);transition:transform .15s ease;}"
                ".btn:active{transform:scale(.97);}"
                ".btn.alt{color:#071216;background:linear-gradient(135deg,#00f5d4,#5efce8);"
                "box-shadow:0 8px 24px rgba(0,245,212,.26);}"
                "</style></head><body><div class='card'>"
                "<h1>AnnieXMusic</h1>"
                "<div class='badge'>● Running &amp; Healthy</div>"
                f"<p>Instance Uptime: <strong>{uptime}s</strong></p>"
                "<p>Velvet Aurora Mini App &amp; 13-in-1 Neon Arcade Ready</p>"
                "<div class='btns'>"
                "<a class='btn' href='/app'>🎵 Music Mini App</a>"
                "<a class='btn alt' href='/game'>🕹️ 13-in-1 Arcade</a>"
                "</div></div></body></html>\n"
            ).encode("utf-8")
            resp = _send_response_bytes(200, "text/html; charset=utf-8", html, method)
        else:
            resp = _send_response_bytes(404, "text/plain; charset=utf-8", b"Not Found", method)

        writer.write(resp)
        drain_timeout = 12.0 if len(resp) > 32768 else 5.0
        await asyncio.wait_for(writer.drain(), timeout=drain_timeout)
    except Exception as e:
        log.debug(f"Web server request handling error: {e}")
    finally:
        try:
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), timeout=2.0)
        except Exception:
            with contextlib.suppress(Exception):
                writer.transport.abort()


async def start_web_server(port: int = None):
    global _server, _CONN_SEM
    if _CONN_SEM is None:
        _CONN_SEM = asyncio.Semaphore(64)
    if _server is not None:
        if _server.is_serving():
            return _server
        await stop_web_server()

    if port is None:
        try:
            port = int(os.environ.get("PORT", "8080"))
        except ValueError:
            port = 8080

    try:
        _server = await asyncio.start_server(
            _handle_request, "0.0.0.0", port, limit=65536, reuse_address=True
        )
        log.info(f"Healthcheck web server running on http://0.0.0.0:{port}")
        return _server
    except Exception as e:
        log.warning(f"Could not bind web server on port {port}: {e}")
        return None


async def stop_web_server():
    global _server, _CONN_SEM
    if _server is not None:
        try:
            _server.close()
            await _server.wait_closed()
            log.info("Healthcheck web server stopped.")
        except Exception as e:
            log.warning(f"Error closing web server: {e}")
        finally:
            _server = None
            _CONN_SEM = None
