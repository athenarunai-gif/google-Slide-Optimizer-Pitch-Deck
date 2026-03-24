"""Fetch slide thumbnails with retry logic (tenacity)."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger(__name__)


@retry(
    retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
async def fetch_thumbnail(url: str, timeout: float = 10.0) -> bytes:
    """Download thumbnail bytes from the given URL, retrying on transient errors."""
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.get(url)
        response.raise_for_status()
        logger.debug("Fetched thumbnail %d bytes from %s", len(response.content), url)
        return response.content


async def fetch_thumbnails(
    urls: list[Optional[str]],
) -> list[Optional[bytes]]:
    """Fetch multiple thumbnails, returning None for missing URLs or fetch failures."""

    async def _safe_fetch(url: Optional[str]) -> Optional[bytes]:
        if not url:
            return None
        try:
            return await fetch_thumbnail(url)
        except Exception as exc:
            logger.warning("Thumbnail fetch failed for %s: %s", url, exc)
            return None

    return await asyncio.gather(*[_safe_fetch(u) for u in urls])
