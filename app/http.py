"""Shared async HTTP client with per-host rate limiting."""

import asyncio
import time
from urllib.parse import urlparse

import httpx

from app.config import BROWSER_UA, REQUEST_DELAY

_client: httpx.AsyncClient | None = None
_host_locks: dict[str, asyncio.Lock] = {}
_host_last: dict[str, float] = {}


def client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=20,
            follow_redirects=True,
            headers={"User-Agent": BROWSER_UA, "Accept-Language": "en-IE,en;q=0.9"},
        )
    return _client


async def close() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def request(method: str, url: str, delay: float = REQUEST_DELAY, **kwargs) -> httpx.Response:
    """Send a request, waiting so the same host is hit at most once per `delay` seconds."""
    host = urlparse(url).netloc
    lock = _host_locks.setdefault(host, asyncio.Lock())
    async with lock:
        wait = _host_last.get(host, 0) + delay - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            resp = await client().request(method, url, **kwargs)
        finally:
            _host_last[host] = time.monotonic()
    return resp
