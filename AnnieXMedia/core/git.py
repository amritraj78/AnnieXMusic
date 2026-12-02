# Authored By Certified Coders © 2025
import asyncio
import base64
import contextlib
import os
import shlex
import subprocess
from typing import Tuple

import config
from AnnieXMedia.core.security import redact_secrets

from ..logging import LOGGER


def install_req(cmd: str) -> Tuple[str, str, int, int]:
    async def install_requirements():
        args = shlex.split(cmd)
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=120.0)
        except asyncio.TimeoutError:
            with contextlib.suppress(Exception):
                process.kill()
                await process.wait()
            return ("", "Timed out after 120s", 124, process.pid or 0)
        return (
            stdout.decode("utf-8", "replace").strip(),
            stderr.decode("utf-8", "replace").strip(),
            process.returncode,
            process.pid,
        )

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(install_requirements())

    args = shlex.split(cmd)
    res = subprocess.run(args, capture_output=True, text=True, timeout=120)
    return (res.stdout.strip(), res.stderr.strip(), res.returncode, 0)


def _git_auth_env(token: str) -> dict[str, str]:
    """Return ephemeral git env vars without writing credentials into .git/config."""
    env = {"GIT_TERMINAL_PROMPT": "0"}
    if token:
        cred = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"Authorization: basic {cred}"
    return env


def git():
    clean_repo = (config.UPSTREAM_REPO or "").strip()
    token = (getattr(config, "GIT_TOKEN", None) or "").strip()
    if os.path.isdir(".git"):
        LOGGER(__name__).info("Git Client Found [VPS DEPLOYER]")
        return
    if any(os.getenv(k) for k in ("KOYEB_APP_NAME", "KOYEB_SERVICE_ID", "RENDER_SERVICE_ID", "RAILWAY_ENVIRONMENT")):
        LOGGER(__name__).info("Container runtime detected [Skipping git bootstrap]")
        return
    if not clean_repo:
        return
    from git import Repo
    from git.exc import GitCommandError, InvalidGitRepositoryError

    try:
        Repo()
        LOGGER(__name__).info("Git Client Found [VPS DEPLOYER]")
    except GitCommandError:
        LOGGER(__name__).info("Invalid Git Command")
    except InvalidGitRepositoryError:
        if not clean_repo:
            return
        try:
            repo = Repo.init()
            origin = (
                repo.remote("origin")
                if "origin" in repo.remotes
                else repo.create_remote("origin", clean_repo)
            )
            if origin.url != clean_repo:
                origin.set_url(clean_repo)
            branch = config.UPSTREAM_BRANCH
            with repo.git.custom_environment(**_git_auth_env(token)):
                origin.fetch(branch, kill_after_timeout=30)
                remote_ref = f"origin/{branch}"
                if branch not in repo.heads:
                    repo.create_head(branch, origin.refs[branch])
                repo.heads[branch].set_tracking_branch(origin.refs[branch])
                repo.heads[branch].checkout(True)
                try:
                    origin.pull(branch, kill_after_timeout=30)
                except GitCommandError:
                    if remote_ref in [str(r) for r in repo.refs]:
                        repo.git.reset("--hard", remote_ref)
            LOGGER(__name__).info("Fetching updates from upstream repository...")
        except Exception as e:
            LOGGER(__name__).warning(f"Git auto-sync skipped: {redact_secrets(str(e))}")
