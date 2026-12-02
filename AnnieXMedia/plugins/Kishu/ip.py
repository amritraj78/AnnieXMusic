# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import ipaddress
import os
import aiohttp
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, LinkPreviewOptions
from AnnieXMedia import app
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

IPINFO_TOKEN = os.getenv("IPINFO_TOKEN", "").strip()
IPQUALITYSCORE_API_KEY = os.getenv("IPQUALITYSCORE_API_KEY", "").strip()

# ---------- Helpers ----------

def _flag_emoji(country_code: str | None) -> str:
    if not country_code or len(country_code) != 2 or not country_code.isascii() or not country_code.isalpha():
        return "🏳️"
    cc = country_code.upper()
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in cc)

def _score_badge(score: int | None) -> tuple[str, str]:
    if score is None:
        return "❓ Unknown", "░░░░░░░░░░ 0/100"
    blocks = max(0, min(10, round(score / 10)))
    bar = "█" * blocks + "░" * (10 - blocks)
    if score <= 20:
        return "✅ Low Risk", f"{bar} {score}/100"
    elif score <= 60:
        return "⚠️ Medium Risk", f"{bar} {score}/100"
    else:
        return "❌ High Risk", f"{bar} {score}/100"

def _escape(v: str | None) -> str:
    return html.escape(v or "N/A")

def _split_asn_org(org: str | None) -> tuple[str, str]:
    if not org:
        return "N/A", "N/A"

    parts = org.split(maxsplit=1)
    if parts and parts[0].startswith("AS"):
        asn = parts[0]
        isp = parts[1] if len(parts) > 1 else "N/A"
        return asn, isp
    return "N/A", org

def _build_card(ip: str, info: dict, score: int | None) -> tuple[str, InlineKeyboardMarkup]:
    country = info.get("country")
    flag = _flag_emoji(country)
    city = info.get("city")
    region = info.get("region")
    loc = info.get("loc")  # "lat,lon"
    org = info.get("org")
    timezone = info.get("timezone")
    postal = info.get("postal")
    asn, isp = _split_asn_org(org)

    badge, bar = _score_badge(score)

    # Safe text
    s_ip      = _escape(ip)
    s_city    = _escape(city)
    s_region  = _escape(region)
    s_country = _escape(country)
    s_postal  = _escape(postal)
    s_tz      = _escape(timezone)
    s_asn     = _escape(asn)
    s_isp     = _escape(isp)

    # Maps + references
    maps_q = loc.replace(" ", "") if loc else ""
    maps_url = f"https://maps.google.com/?q={maps_q}" if maps_q else f"https://duckduckgo.com/?q={s_ip}"
    ipinfo_url = f"https://ipinfo.io/{s_ip}"
    ipqs_url = f"https://www.ipqualityscore.com/free-ip-lookup-proxy-vpn-test/lookup/{s_ip}"
    abuse_url = f"https://www.abuseipdb.com/check/{s_ip}"

    text = (
        "<b>🔎 IP Intelligence</b>\n"
        f"{flag} <b>{s_ip}</b>\n"
        "\n"
        "┏━━━━━━━━━━━━━━━━━━━\n"
        f"┃ <b>Risk</b> : {badge}\n"
        f"┃ <code>{bar}</code>\n"
        "┗━━━━━━━━━━━━━━━━━━━\n"
        "\n"
        f"🏙️ <b>City</b> : <code>{s_city}</code>\n"
        f"🗺️ <b>Region</b> : <code>{s_region}</code>\n"
        f"🌍 <b>Country</b> : <code>{s_country}</code>\n"
        f"📮 <b>Postal</b> : <code>{s_postal}</code>\n"
        f"🕒 <b>Timezone</b> : <code>{s_tz}</code>\n"
        f"🏢 <b>ISP</b> : <code>{s_isp}</code>\n"
        f"🔢 <b>ASN</b> : <code>{s_asn}</code>\n"
    )

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🗺️ View on Maps", url=maps_url),
                InlineKeyboardButton("ℹ️ ipinfo", url=ipinfo_url),
            ],
            [
                InlineKeyboardButton("🛡️ IPQualityScore", url=ipqs_url),
                InlineKeyboardButton("🚫 AbuseIPDB", url=abuse_url),
            ],
        ]
    )
    return text, keyboard

# ---------- API Calls (async) ----------

async def fetch_ipinfo(session: aiohttp.ClientSession, ip: str) -> dict | None:
    token = os.getenv("IPINFO_TOKEN", IPINFO_TOKEN).strip()
    url = f"https://ipinfo.io/{ip}/json"
    params = {"token": token} if token else None
    try:
        async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as r:
            if r.status == 200:
                data = await r.json(content_type=None)
                return data if isinstance(data, dict) else None
    except Exception:
        pass
    return None

async def fetch_ipqs(session: aiohttp.ClientSession, ip: str) -> int | None:
    api_key = os.getenv("IPQUALITYSCORE_API_KEY", IPQUALITYSCORE_API_KEY).strip()
    if not api_key:
        return None
    url = f"https://ipqualityscore.com/api/json/ip/{api_key}/{ip}"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=12)) as r:
            if r.status == 200:
                data = await r.json(content_type=None)
                fs = data.get("fraud_score") if isinstance(data, dict) else None
                if fs is None or isinstance(fs, bool):
                    return None
                try:
                    return max(0, min(100, int(float(fs))))
                except (TypeError, ValueError):
                    return None
    except Exception:
        pass
    return None

# ---------- Command ----------

@app.on_message(filters.command(["ip"]) & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def ip_info_and_score(_, message):
    if len(message.command) != 2:
        await message.reply_text(
            "Please provide an IP address.\n"
            "Example: <code>/ip 8.8.8.8</code>",
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return

    ip_raw = message.command[1].strip()

    # Validate IP
    try:
        ip_obj = ipaddress.ip_address(ip_raw)
        if not ip_obj.is_global:
            await message.reply_text(
                "That looks like a <b>non-routable</b> or <b>private</b> address. "
                "Please provide a public IP.",
                parse_mode=ParseMode.HTML,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
            return
        ip_norm = ip_obj.compressed
    except ValueError:
        await message.reply_text(
            "Invalid IP format. Please provide a valid IPv4 or IPv6 address.\n"
            "Example: <code>/ip 1.1.1.1</code>",
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return

    wait_msg = await message.reply_text("Analyzing IP… <i>fetching intelligence</i> 🔍", parse_mode=ParseMode.HTML)

    session = await get_http_session()
    ipinfo, score = await asyncio.gather(
        fetch_ipinfo(session, ip_norm),
        fetch_ipqs(session, ip_norm),
    )

    if not ipinfo and score is None:
        with contextlib.suppress(Exception):
            await wait_msg.edit_text(
                "Unable to fetch details for the provided IP at the moment. Please try again later."
            )
        return

    text, keyboard = _build_card(ip_norm, ipinfo or {}, score)
    with contextlib.suppress(Exception):
        await wait_msg.edit_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
