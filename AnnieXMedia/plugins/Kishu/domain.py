# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import ipaddress
import json
import re
import socket
from datetime import datetime, timezone
from pyrogram import filters
from pyrogram.enums import ParseMode

from AnnieXMedia import app
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.security import fetch_url_limited
from config import BANNED_USERS

_DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$"
)


async def get_domain_info(domain_name):
    def _lookup():
        import whois

        return whois.whois(domain_name)

    try:
        return await asyncio.to_thread(_lookup)
    except Exception as e:
        LOGGER(__name__).debug(f"[WHOIS Error] {e}")
        return None


def get_domain_age(creation_date):
    if isinstance(creation_date, list):
        creation_date = creation_date[0] if creation_date else None
    if not creation_date or not isinstance(creation_date, datetime):
        return None
    now = datetime.now(timezone.utc) if creation_date.tzinfo else datetime.now()
    try:
        return (now - creation_date).days // 365
    except Exception:
        return None


async def get_ip_location(ip: str):
    try:
        addr = ipaddress.ip_address(ip)
        if not addr.is_global:
            return None
        ok, status, _, body = await fetch_url_limited(
            f"https://ipwho.is/{addr}",
            max_bytes=64 * 1024,
            max_redirects=2,
            timeout=8.0,
        )
        if ok and status == 200 and body:
            data = json.loads(body.decode("utf-8", errors="replace"))
            if data.get("success"):
                return data
    except Exception as e:
        LOGGER(__name__).debug(f"[IP Geo Error] {e}")
    return None


def _clean_html(val) -> str:
    if not val:
        return "N/A"
    return html.escape(str(val))


async def format_info(info, fallback_domain: str, pre_ip: str | None = None):
    def clean(item):
        if isinstance(item, list):
            return item[0] if item else None
        return item

    domain = clean(getattr(info, "domain_name", None)) or fallback_domain
    registrar = clean(getattr(info, "registrar", None))
    creation = clean(getattr(info, "creation_date", None))
    expiry = clean(getattr(info, "expiration_date", None))
    ns_raw = getattr(info, "name_servers", None)
    if isinstance(ns_raw, (list, set, tuple)):
        nameservers = ", ".join(str(x) for x in sorted(ns_raw, key=str)) or "N/A"
    elif ns_raw:
        nameservers = str(ns_raw)
    else:
        nameservers = "N/A"
    age = get_domain_age(creation)

    if pre_ip and pre_ip != "Unavailable":
        ip = pre_ip
    else:
        try:
            ip = await asyncio.to_thread(socket.gethostbyname, str(domain))
        except Exception:
            ip = "Unavailable"

    location_data = await get_ip_location(ip) if ip != "Unavailable" else None
    if location_data:
        location = f"{location_data.get('country', 'Unknown')}, {location_data.get('city', 'Unknown')}"
    else:
        location = "Unavailable"

    created_str = html.escape(creation.strftime("%Y-%m-%d") if hasattr(creation, "strftime") else str(creation or "N/A"))
    expiry_str = html.escape(expiry.strftime("%Y-%m-%d") if hasattr(expiry, "strftime") else str(expiry or "N/A"))

    return (
        f"<b>ᴅᴏᴍᴀɪɴ ɴᴀᴍᴇ</b>: <code>{_clean_html(domain)}</code>\n"
        f"<b>ʀᴇɢɪsᴛʀᴀʀ</b>: {_clean_html(registrar)}\n"
        f"<b>ᴄʀᴇᴀᴛɪᴏɴ ᴅᴀᴛᴇ</b>: {created_str}\n"
        f"<b>ᴇxᴘɪʀᴀᴛɪᴏɴ ᴅᴀᴛᴇ</b>: {expiry_str}\n"
        f"<b>ᴅᴏᴍᴀɪɴ ᴀɢᴇ</b>: {age if age is not None else 'N/A'} years\n"
        f"<b>ɪᴘ ᴀᴅᴅʀᴇss</b>: <code>{_clean_html(ip)}</code>\n"
        f"<b>ʟᴏᴄᴀᴛɪᴏɴ</b>: {_clean_html(location)}\n"
        f"<b>ɴᴀᴍᴇsᴇʀᴠᴇʀs</b>: {_clean_html(nameservers)}\n"
    )


@app.on_message(filters.command("domain") & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def domain_lookup(_, message):
    if len(message.command) < 2:
        return await message.reply(
            "Please provide a domain name. Example: <code>/domain heroku.com</code>",
            parse_mode=ParseMode.HTML,
        )

    parts = (message.text or message.caption or "").split(maxsplit=1)
    domain_name = parts[1].strip().rstrip(".").lower() if len(parts) > 1 else ""
    if not _DOMAIN_RE.match(domain_name):
        return await message.reply("⚠️ Please provide a valid public domain name.")
    status = await message.reply("🔎 Looking up domain...")

    async def _resolve_ip_safe():
        try:
            return await asyncio.to_thread(socket.gethostbyname, domain_name)
        except Exception:
            return "Unavailable"

    data, resolved_ip = await asyncio.gather(
        get_domain_info(domain_name),
        _resolve_ip_safe(),
    )

    if not data or not getattr(data, "domain_name", None):
        return await status.edit("⚠️ Failed to retrieve WHOIS data.")

    response = await format_info(data, domain_name, pre_ip=resolved_ip)
    with contextlib.suppress(Exception):
        await status.edit(response, parse_mode=ParseMode.HTML)
