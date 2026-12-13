# Authored By Certified Coders © 2025
import asyncio
import html
import re
from urllib.parse import parse_qsl, quote, urlsplit
import aiohttp
from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.enums import ParseMode

from AnnieXMedia import app
from AnnieXMedia.core.http_pool import get_http_session
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import redact_secrets, resolve_safe_target

mongo_url_pattern = re.compile(r"^mongodb(?:\+srv)?://[^\s]+$")
_MONGO_SEM = asyncio.Semaphore(3)
_FORBIDDEN_MONGO_PARAMS = {
    "tlscafile",
    "tlscertificatekeyfile",
    "tlscrlfile",
    "ssl_ca_certs",
    "ssl_certfile",
    "ssl_keyfile",
    "ssl_crlfile",
    "authmechanismproperties",
}


async def _resolve_srv_targets(host: str) -> list[str]:
    qname = f"_mongodb._tcp.{host}"
    try:
        import dns.asyncresolver  # type: ignore

        answers = await dns.asyncresolver.resolve(qname, "SRV", lifetime=5.0)
        targets = []
        for rdata in answers:
            t = str(getattr(rdata, "target", "")).rstrip(".")
            if t:
                targets.append(t)
        return targets
    except ImportError:
        pass
    except Exception:
        return []

    session = await get_http_session()
    doh_endpoints = (
        f"https://cloudflare-dns.com/dns-query?name={quote(qname, safe='')}&type=SRV",
        f"https://dns.google/resolve?name={quote(qname, safe='')}&type=SRV",
    )
    for endpoint in doh_endpoints:
        try:
            async with session.get(
                endpoint,
                headers={"Accept": "application/dns-json"},
                timeout=aiohttp.ClientTimeout(total=5),
            ) as resp:
                if resp.status != 200:
                    continue
                payload = await resp.json(content_type=None)
                if payload.get("Status") != 0:
                    continue
                targets = []
                for ans in payload.get("Answer") or ():
                    if ans.get("type") != 33:
                        continue
                    parts = str(ans.get("data") or "").split()
                    if len(parts) == 4:
                        t = parts[3].rstrip(".")
                        if t:
                            targets.append(t)
                if targets:
                    return targets
        except Exception:
            continue
    return []


async def _is_safe_mongo_url(url: str) -> tuple[bool, str]:
    try:
        parsed = urlsplit(url)
    except Exception:
        return False, "Invalid MongoDB URI."

    if parsed.scheme not in ("mongodb", "mongodb+srv"):
        return False, "Unsupported URI scheme."

    # Reject local unix-domain socket references or forbidden file-reading TLS params
    raw_authority = parsed.netloc.rsplit("@", 1)[-1]
    if not raw_authority or "%2f" in raw_authority.lower() or "/" in raw_authority:
        return False, "Invalid host specification."

    for key, val in parse_qsl(parsed.query, keep_blank_values=True):
        k_low = key.lower()
        if k_low in _FORBIDDEN_MONGO_PARAMS:
            return False, f"Forbidden query option: {key}"
        if parsed.scheme == "mongodb+srv" and k_low == "directconnection" and str(val).lower() in ("true", "1", "yes"):
            return False, "directConnection=true is not supported with mongodb+srv URIs."

    hosts = [h.strip() for h in raw_authority.split(",") if h.strip()]
    if not hosts:
        return False, "No MongoDB host provided."
    if parsed.scheme == "mongodb+srv" and (len(hosts) > 1 or ":" in hosts[0]):
        return False, "mongodb+srv URIs must specify a single hostname without a port."

    if parsed.scheme == "mongodb+srv":
        srv_host = hosts[0]
        if srv_host.startswith("["):
            return False, "Invalid hostname in mongodb+srv URI."
        targets = await _resolve_srv_targets(srv_host)
        if not targets:
            return False, "Unresolvable or blocked mongodb+srv SRV record."
        for target in targets:
            ok, _, _ = await resolve_safe_target(f"http://{target}/")
            if not ok:
                return False, "Internal, private, or unresolvable MongoDB SRV host is blocked."
        return True, ""

    for host_port in hosts:
        if host_port.startswith("["):
            host = host_port[1:].split("]", 1)[0]
            target_url = f"http://[{host}]/"
        else:
            host = host_port.split(":", 1)[0]
            target_url = f"http://{host}/"
        if not host:
            return False, "No MongoDB host provided."
        ok, _, _ = await resolve_safe_target(target_url)
        if not ok:
            return False, "Internal, private, or unresolvable MongoDB host is blocked."

    return True, ""


def _test_mongo_sync(url: str):
    from pymongo import MongoClient

    client = MongoClient(url, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000, socketTimeoutMS=5000)
    try:
        client.server_info()
    finally:
        client.close()


@app.on_message(
    filters.command("mongochk")
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def mongo_command(client: Client, message: Message):
    if len(message.command) < 2:
        return await message.reply_text(
            "❌ <b>Usage:</b> <code>/mongochk &lt;your_mongodb_url&gt;</code>",
            parse_mode=ParseMode.HTML,
        )

    mongo_url = message.command[1].strip()

    if not re.match(mongo_url_pattern, mongo_url):
        return await message.reply_text(
            "❌ <b>Invalid MongoDB URL format.</b>\nIt should start with <code>mongodb://</code> or <code>mongodb+srv://</code>.",
            parse_mode=ParseMode.HTML,
        )

    safe, reason = await _is_safe_mongo_url(mongo_url)
    if not safe:
        return await message.reply_text(
            f"❌ <b>Rejected:</b> {html.escape(reason)}",
            parse_mode=ParseMode.HTML,
        )

    try:
        async with _MONGO_SEM:
            await asyncio.to_thread(_test_mongo_sync, mongo_url)
        await message.reply_text(
            "✅ <b>MongoDB URL is valid and connection was successful.</b>",
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        safe_err = html.escape(redact_secrets(str(e)))
        await message.reply_text(
            f"❌ <b>Failed to connect to MongoDB:</b>\n<code>{safe_err}</code>",
            parse_mode=ParseMode.HTML,
        )
