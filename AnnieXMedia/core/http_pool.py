# Authored By Certified Coders © 2025
"""Shared aiohttp ClientSession pool with zero internal package dependencies."""
import asyncio
from typing import Optional

import aiohttp
from aiohttp import TCPConnector

_session: Optional[aiohttp.ClientSession] = None
_session_lock = asyncio.Lock()


async def get_http_session() -> aiohttp.ClientSession:
    global _session
    if _session and not _session.closed:
        return _session
    async with _session_lock:
        if _session and not _session.closed:
            return _session
        timeout = aiohttp.ClientTimeout(total=600, sock_connect=20, sock_read=60)
        connector = TCPConnector(limit=32, limit_per_host=8, ttl_dns_cache=300, enable_cleanup_closed=True)
        _session = aiohttp.ClientSession(timeout=timeout, connector=connector)
        return _session


async def close_http_session() -> None:
    global _session
    async with _session_lock:
        if _session and not _session.closed:
            await _session.close()
        _session = None
