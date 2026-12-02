# Authored By Certified Coders © 2025
import asyncio
import html

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import Message

from AnnieXMedia import app
from AnnieXMedia.misc import SUDOERS
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err

_SPEEDTEST_LOCK = asyncio.Lock()


def run_speedtest():
    import speedtest

    test = speedtest.Speedtest(secure=True)
    test.get_best_server()
    test.download()
    test.upload()
    try:
        test.results.share()
    except Exception:
        pass
    return test.results.dict()


@app.on_message(
    filters.command(["speedtest", "spt"])
    & SUDOERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
@language
async def speedtest_function(_, message: Message, lang):
    if _SPEEDTEST_LOCK.locked():
        return await message.reply_text("⏳ A speedtest is already in progress. Please wait.")
    m = None
    try:
        async with _SPEEDTEST_LOCK:
            m = await message.reply_text(lang["server_11"], parse_mode=ParseMode.HTML)
            await m.edit_text(lang["server_12"], parse_mode=ParseMode.HTML)

            result = await asyncio.wait_for(asyncio.to_thread(run_speedtest), timeout=120.0)

            await m.edit_text(lang["server_13"], parse_mode=ParseMode.HTML)

            client_info = result.get("client") or {}
            server_info = result.get("server") or {}
            output = lang["server_15"].format(
                html.escape(str(client_info.get("isp", "Unknown"))),
                html.escape(str(client_info.get("country", "Unknown"))),
                html.escape(str(server_info.get("name", "Unknown"))),
                html.escape(str(server_info.get("country", "Unknown"))),
                html.escape(str(server_info.get("cc", ""))),
                html.escape(str(server_info.get("sponsor", "Unknown"))),
                server_info.get("latency", 0),
                result.get("ping", 0),
            )

            await m.edit_text(lang["server_14"], parse_mode=ParseMode.HTML)
            share_url = result.get("share")
            if isinstance(share_url, str) and share_url.startswith(("http://", "https://")):
                try:
                    await message.reply_photo(photo=share_url, caption=output, parse_mode=ParseMode.HTML)
                except Exception:
                    await message.reply_text(output, parse_mode=ParseMode.HTML)
            else:
                await message.reply_text(output, parse_mode=ParseMode.HTML)
            try:
                await m.delete()
            except Exception:
                pass

    except Exception as e:
        err_txt = f"<code>{html.escape(str(e))}</code>"
        if m is not None:
            try:
                await m.edit_text(err_txt, parse_mode=ParseMode.HTML)
                return
            except Exception:
                pass
        await message.reply_text(err_txt, parse_mode=ParseMode.HTML)
