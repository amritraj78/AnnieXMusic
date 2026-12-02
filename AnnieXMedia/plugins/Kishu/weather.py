# Authored By Certified Coders © 2025
import contextlib
import html
import os
import aiohttp
from pyrogram import Client, filters, enums
from pyrogram.types import Message
from AnnieXMedia import app
from AnnieXMedia.core.security import redact_secrets
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.downloader import get_http_session
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

weather_apikey = os.getenv("WEATHER_API_KEY", "").strip()
_OPEN_METEO_GEO = "https://geocoding-api.open-meteo.com/v1/search"
_OPEN_METEO_CUR = "https://api.open-meteo.com/v1/forecast"
get_coords_url = "https://api.weather.com/v3/location/search"
weather_data_url = "https://api.weather.com/v3/aggcommon/v3-wx-observations-current"

headers = {
    "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 12; M2012K11AG Build/SQ1D.211205.017)"
}

_WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 71: "Light snow", 73: "Snow",
    80: "Rain showers", 95: "Thunderstorm",
}


async def _fetch_open_meteo(http: aiohttp.ClientSession, query: str) -> str | None:
    async with http.get(
        _OPEN_METEO_GEO,
        params={"name": query, "count": 1, "language": "en", "format": "json"},
        timeout=aiohttp.ClientTimeout(total=12),
    ) as resp:
        if resp.status != 200:
            return None
        geo = await resp.json(content_type=None)
    results = geo.get("results") if isinstance(geo, dict) else None
    if not isinstance(results, list) or not results or not isinstance(results[0], dict):
        return None
    loc = results[0]
    lat, lon = loc.get("latitude"), loc.get("longitude")
    if lat is None or lon is None:
        return None
    loc_label = ", ".join(str(x) for x in (loc.get("name"), loc.get("admin1"), loc.get("country")) if x)
    async with http.get(
        _OPEN_METEO_CUR,
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
        },
        timeout=aiohttp.ClientTimeout(total=12),
    ) as wresp:
        if wresp.status != 200:
            return None
        wdata = await wresp.json(content_type=None)
    cur = wdata.get("current") if isinstance(wdata, dict) else None
    if not isinstance(cur, dict):
        return None
    cond = _WMO_CODES.get(cur.get("weather_code"), "Unavailable")
    return (
        f"<b>{html.escape(loc_label or query)}</b> 🌍\n\n"
        f"🌡️ <b>ᴛᴇᴍᴘᴇʀᴀᴛᴜʀᴇ:</b> <code>{html.escape(str(cur.get('temperature_2m', 'N/A')))} °C</code>\n"
        f"🥵 <b>ғᴇᴇʟs ʟɪᴋᴇ:</b> <code>{html.escape(str(cur.get('apparent_temperature', 'N/A')))} °C</code>\n"
        f"💧 <b>ʜᴜᴍɪᴅɪᴛʏ:</b> <code>{html.escape(str(cur.get('relative_humidity_2m', 'N/A')))}%</code>\n"
        f"💨 <b>ᴡɪɴᴅ:</b> <code>{html.escape(str(cur.get('wind_speed_10m', 'N/A')))} km/h</code>\n"
        f"☁️ <b>ᴄᴏɴᴅɪᴛɪᴏɴ:</b> <i>{html.escape(cond)}</i>"
    )


@app.on_message(filters.command("weather") & ~filters.forwarded & ~filters.via_bot & ~BANNED_USERS)
@capture_err
async def weather_command(client: Client, message: Message):
    if len(message.command) == 1:
        return await message.reply_text(
            "<b>ᴜsᴀɢᴇ:</b> <code>/weather city</code>\nExample: <code>/weather delhi</code>",
            parse_mode=enums.ParseMode.HTML
        )

    parts = (message.text or message.caption or "").split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    if not query or len(query) > 120:
        return await message.reply_text(
            "❌ <b>Please enter a valid city name.</b>",
            parse_mode=enums.ParseMode.HTML
        )

    try:
        http = await get_http_session()
        api_key = os.getenv("WEATHER_API_KEY", weather_apikey).strip()
        if not api_key:
            weather_text = await _fetch_open_meteo(http, query)
            if not weather_text:
                return await message.reply_text(
                    "❌ <b>Location not found.</b> Please try a different city.",
                    parse_mode=enums.ParseMode.HTML,
                )
            return await message.reply_text(weather_text, parse_mode=enums.ParseMode.HTML)

        async with http.get(
            get_coords_url,
            headers=headers,
            params={
                "apiKey": api_key,
                "format": "json",
                "language": "en",
                "query": query
            },
            timeout=aiohttp.ClientTimeout(total=15),
        ) as coord_response:
            if coord_response.status != 200:
                return await message.reply_text(
                    "❌ <b>Location not found.</b> Please try a different city.",
                    parse_mode=enums.ParseMode.HTML
                )
            try:
                coord_data = await coord_response.json(content_type=None)
            except Exception:
                coord_data = {}

        loc_obj = coord_data.get("location") if isinstance(coord_data, dict) else None
        if not isinstance(loc_obj, dict):
            loc_obj = {}
        lat_list = loc_obj.get("latitude") or []
        lon_list = loc_obj.get("longitude") or []
        addr_list = loc_obj.get("address") or []
        if not lat_list or not lon_list or not addr_list:
            return await message.reply_text(
                "❌ <b>Location not found.</b> Please try a different city.",
                parse_mode=enums.ParseMode.HTML
            )

        latitude = lat_list[0]
        longitude = lon_list[0]
        location_name = html.escape(str(addr_list[0]))

        async with http.get(
            weather_data_url,
            headers=headers,
            params={
                "apiKey": api_key,
                "format": "json",
                "language": "en",
                "geocode": f"{latitude},{longitude}",
                "units": "m"
            },
            timeout=aiohttp.ClientTimeout(total=15),
        ) as weather_response:
            if weather_response.status != 200:
                return await message.reply_text(
                    "⚠️ <b>Weather data not available</b> at the moment.",
                    parse_mode=enums.ParseMode.HTML
                )
            try:
                weather_data = await weather_response.json(content_type=None)
            except Exception:
                weather_data = {}
        obs = weather_data.get("v3-wx-observations-current") if isinstance(weather_data, dict) else None

        if not isinstance(obs, dict) or not obs:
            return await message.reply_text(
                "⚠️ <b>Weather data not available</b> at the moment.",
                parse_mode=enums.ParseMode.HTML
            )

        weather_text = (
            f"<b>{location_name}</b> 🌍\n\n"
            f"🌡️ <b>ᴛᴇᴍᴘᴇʀᴀᴛᴜʀᴇ:</b> <code>{html.escape(str(obs.get('temperature', 'N/A')))} °C</code>\n"
            f"🥵 <b>ғᴇᴇʟs ʟɪᴋᴇ:</b> <code>{html.escape(str(obs.get('temperatureFeelsLike', 'N/A')))} °C</code>\n"
            f"💧 <b>ʜᴜᴍɪᴅɪᴛʏ:</b> <code>{html.escape(str(obs.get('relativeHumidity', 'N/A')))}%</code>\n"
            f"💨 <b>ᴡɪɴᴅ:</b> <code>{html.escape(str(obs.get('windSpeed', 'N/A')))} km/h</code>\n"
            f"☁️ <b>ᴄᴏɴᴅɪᴛɪᴏɴ:</b> <i>{html.escape(str(obs.get('wxPhraseLong', 'N/A')))}</i>"
        )

        await message.reply_text(weather_text, parse_mode=enums.ParseMode.HTML)

    except Exception as e:
        LOGGER(__name__).warning(f"Error in /weather: {redact_secrets(str(e))}")
        with contextlib.suppress(Exception):
            await message.reply_text(
                "❌ <b>An error occurred</b> while fetching the weather. Please try again later.",
                parse_mode=enums.ParseMode.HTML
            )
