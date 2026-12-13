# Authored By Certified Coders © 2025
import asyncio
import contextlib
import html
import os
import shutil
import sys
from datetime import datetime

from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import LinkPreviewOptions

import config
from AnnieXMedia import app
from AnnieXMedia.misc import HAPP, SUDOERS, is_heroku as _misc_is_heroku
from AnnieXMedia.utils.database import (
    get_active_chats,
    remove_active_chat,
    remove_active_video_chat,
)
from AnnieXMedia.utils.decorators.language import language
from AnnieXMedia.utils.errors import capture_err
from AnnieXMedia.utils.pastebin import ANNIEBIN
from AnnieXMedia.utils.security import redact_secrets
from AnnieXMedia.utils.sys import graceful_shutdown_for_exec


async def is_heroku():
    return _misc_is_heroku()


def cleanup_storage():
    folders_to_clean = ["downloads", "raw_files", "cache", "playback"]
    for folder in folders_to_clean:
        if os.path.exists(folder):
            for item in os.listdir(folder):
                item_path = os.path.join(folder, item)
                try:
                    if os.path.isfile(item_path) or os.path.islink(item_path):
                        os.unlink(item_path)
                    elif os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                except Exception:
                    pass
        else:
            os.makedirs(folder, exist_ok=True)


def _git_collect_updates(branch: str):
    from git import Repo

    repo = Repo()
    remote_url = redact_secrets(repo.remotes.origin.url).split(".git")[0]
    commits = list(repo.iter_commits(f"HEAD..origin/{branch}"))
    return remote_url, commits


@app.on_message(filters.command(["getlog", "logs", "getlogs"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def log_(client, message, _):
    try:
        target_chat = (
            message.chat.id
            if str(getattr(message.chat, "type", "")).endswith("PRIVATE") or message.chat.id == config.LOGGER_ID
            else config.OWNER_ID
        )
        await app.send_document(chat_id=target_chat, document="log.txt")
        if target_chat != message.chat.id:
            await message.reply_text("✅ Logs sent securely to the owner's DM.")
    except Exception:
        await message.reply_text(_["server_1"])


@app.on_message(filters.command(["update", "gitpull"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
@language
async def update_(client, message, _):
    if await is_heroku() and HAPP is None:
        return await message.reply_text(_["server_2"])

    response = await message.reply_text(_["server_3"])
    from git import Repo
    from git.exc import GitCommandError, InvalidGitRepositoryError

    try:
        await asyncio.to_thread(Repo)
    except GitCommandError:
        return await response.edit(_["server_4"])
    except InvalidGitRepositoryError:
        return await response.edit(_["server_5"])

    async def _comm_bounded(proc, timeout: float = 45.0):
        try:
            return await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
                await proc.wait()
            raise

    fetch_proc = await asyncio.create_subprocess_exec(
        "git", "fetch", "origin", config.UPSTREAM_BRANCH,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, fetch_err = await _comm_bounded(fetch_proc, timeout=35.0)
    except asyncio.TimeoutError:
        return await response.edit("❌ Git fetch timed out.", parse_mode=ParseMode.HTML)
    if fetch_proc.returncode != 0:
        err_txt = html.escape(redact_secrets((fetch_err or b"").decode("utf-8", "ignore"))[:250])
        return await response.edit(f"❌ Git fetch failed:\n<code>{err_txt}</code>", parse_mode=ParseMode.HTML)

    repo_url, commits = await asyncio.to_thread(_git_collect_updates, config.UPSTREAM_BRANCH)
    if not commits:
        return await response.edit(_["server_6"])

    ordinal = lambda num: "%d%s" % (
        num,
        "tsnrhtdd"[(num // 10 % 10 != 1) * (num % 10 < 4) * num % 10 :: 4],
    )
    updates = ""
    safe_repo = html.escape(repo_url, quote=True)
    counts = await asyncio.to_thread(lambda: [c.count() for c in commits])
    for info, c_num in zip(commits, counts):
        dt = datetime.fromtimestamp(info.committed_date)
        summary = html.escape(str(info.summary))
        author = html.escape(str(info.author))
        updates += (
            f"<b>\u2793 #{c_num}: <a href=\"{safe_repo}/commit/{info}\">{summary}</a> ʙʏ -> {author}</b>\n"
            f"\t\t\t\t<b>\u279e ᴄᴏᴍᴍɪᴛᴇᴅ ᴏɴ :</b> {ordinal(int(dt.strftime('%d')))} "
            f"{dt.strftime('%b')}, {dt.strftime('%Y')}\n\n"
        )

    _update_response_ = (
        "<b>ᴀ ɴᴇᴡ ᴜᴩᴅᴀᴛᴇ ɪs ᴀᴠᴀɪʟᴀʙʟᴇ ғᴏʀ ᴛʜᴇ ʙᴏᴛ !</b>\n\n"
        "\u2793 ᴩᴜsʜɪɴɢ ᴜᴩᴅᴀᴛᴇs ɴᴏᴡ\n\n"
        "<b><u>ᴜᴩᴅᴀᴛᴇs:</u></b>\n\n"
    )
    _final_updates_ = _update_response_ + updates

    if len(_final_updates_) > 4096:
        url = await ANNIEBIN(updates)
        link_html = f"<a href=\"{html.escape(url, quote=True)}\">ᴄʜᴇᴄᴋ ᴜᴩᴅᴀᴛᴇs</a>" if url else "Check git log"
        nrs = await response.edit(
            f"<b>ᴀ ɴᴇᴡ ᴜᴩᴅᴀᴛᴇ ɪs ᴀᴠᴀɪʟᴀʙʟᴇ ғᴏʀ ᴛʜᴇ ʙᴏᴛ !</b>\n\n"
            f"\u2793 ᴩᴜsʜɪɴɢ ᴜᴩᴅᴀᴛᴇs ɴᴏᴡ\n\n"
            f"<u><b>ᴜᴩᴅᴀᴛᴇs :</b></u>\n\n{link_html}",
            parse_mode=ParseMode.HTML,
        )
    else:
        nrs = await response.edit(
            _final_updates_,
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )

    pull_proc = await asyncio.create_subprocess_exec(
        "git", "pull", "--ff-only",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, pull_err = await _comm_bounded(pull_proc, timeout=35.0)
    except asyncio.TimeoutError:
        return await response.edit("❌ Git pull timed out.", parse_mode=ParseMode.HTML)
    if pull_proc.returncode != 0:
        err_txt = html.escape(redact_secrets((pull_err or b"").decode("utf-8", "ignore"))[:300])
        return await response.edit(f"❌ Git pull failed:\n<code>{err_txt}</code>", parse_mode=ParseMode.HTML)

    comp_proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "compileall", "-q", "AnnieXMedia", "strings", "config.py",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, comp_err = await _comm_bounded(comp_proc, timeout=45.0)
    except asyncio.TimeoutError:
        return await response.edit("❌ Update aborted (compile check timed out).", parse_mode=ParseMode.HTML)
    if comp_proc.returncode != 0:
        err_txt = html.escape((comp_err or b"").decode("utf-8", "ignore")[:300])
        return await response.edit(
            f"❌ Update aborted (syntax verification failed):\n<code>{err_txt}</code>",
            parse_mode=ParseMode.HTML,
        )

    try:
        served_chats = await get_active_chats()
        sem = asyncio.Semaphore(10)

        async def _notify_upd(cid):
            async with sem:
                with contextlib.suppress(Exception):
                    await app.send_message(chat_id=int(cid), text=_["server_8"].format(app.mention), parse_mode=ParseMode.HTML)
                with contextlib.suppress(Exception):
                    await remove_active_chat(cid)
                    await remove_active_video_chat(cid)

        await asyncio.gather(*(_notify_upd(x) for x in served_chats))
        base_txt = html.escape(str(getattr(nrs, "text", None) or "")[:3600])
        await response.edit(f"{base_txt}\n\n{_['server_7']}", parse_mode=ParseMode.HTML)
    except Exception:
        pass

    await asyncio.to_thread(cleanup_storage)

    if await is_heroku() and HAPP is not None:
        try:
            await asyncio.to_thread(HAPP.restart)
            return
        except Exception as err:
            with contextlib.suppress(Exception):
                base_txt = html.escape(str(getattr(nrs, "text", None) or "")[:3600])
                await response.edit(f"{base_txt}\n\n{_['server_9']}", parse_mode=ParseMode.HTML)
            return await app.send_message(
                chat_id=config.LOGGER_ID,
                text=_["server_10"].format(html.escape(redact_secrets(str(err)))),
                parse_mode=ParseMode.HTML,
            )
    await graceful_shutdown_for_exec()
    os.execv(sys.executable, [sys.executable, "-m", "AnnieXMedia"])


@app.on_message(filters.command(["restart"]) & SUDOERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def restart_(_, message):
    response = await message.reply_text("ʀᴇsᴛᴀʀᴛɪɴɢ...")
    ac_chats = await get_active_chats()
    sem = asyncio.Semaphore(10)

    async def _notify_rst(cid):
        async with sem:
            with contextlib.suppress(Exception):
                await app.send_message(
                    chat_id=int(cid),
                    text=f"{app.mention} ɪs ʀᴇsᴛᴀʀᴛɪɴɢ...\n\nʏᴏᴜ ᴄᴀɴ sᴛᴀʀᴛ ᴩʟᴀʏɪɴɢ ᴀɢᴀɪɴ ᴀғᴛᴇʀ 15-20 sᴇᴄᴏɴᴅs.",
                    parse_mode=ParseMode.HTML,
                )
            with contextlib.suppress(Exception):
                await remove_active_chat(cid)
                await remove_active_video_chat(cid)

    await asyncio.gather(*(_notify_rst(x) for x in ac_chats))

    await asyncio.to_thread(cleanup_storage)

    await response.edit_text(
        "» ʀᴇsᴛᴀʀᴛ ᴘʀᴏᴄᴇss sᴛᴀʀᴛᴇᴅ, ᴘʟᴇᴀsᴇ ᴡᴀɪᴛ ғᴏʀ ғᴇᴡ sᴇᴄᴏɴᴅs ᴜɴᴛɪʟ ᴛʜᴇ ʙᴏᴛ sᴛᴀʀᴛs..."
    )

    await graceful_shutdown_for_exec()
    os.execv(sys.executable, [sys.executable, "-m", "AnnieXMedia"])
