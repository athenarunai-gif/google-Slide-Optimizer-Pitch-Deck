"""Google Slides API client.

Wraps the google-api-python-client calls behind a clean async-friendly interface.
In Phase 1 this is a thin wrapper; Phase 2 will add OAuth token refresh.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import httpx
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)


class GoogleSlidesClient:
    """Synchronous Google Slides API wrapped for use in async FastAPI handlers."""

    def __init__(self, access_token: str) -> None:
        self._credentials = Credentials(token=access_token)

    def _service(self):
        return build("slides", "v1", credentials=self._credentials, cache_discovery=False)

    def get_presentation(self, presentation_id: str) -> dict[str, Any]:
        """Return the full Slides API presentation resource."""
        try:
            service = self._service()
            return service.presentations().get(presentationId=presentation_id).execute()
        except HttpError as exc:
            logger.error("Slides API error for %s: %s", presentation_id, exc)
            raise

    def get_thumbnail(self, presentation_id: str, slide_index: int) -> Optional[str]:
        """Return the thumbnail URL for a specific slide."""
        try:
            service = self._service()
            page_id = f"p{slide_index + 1}"  # naive; Phase 2 resolves real page IDs
            result = (
                service.presentations()
                .pages()
                .getThumbnail(
                    presentationId=presentation_id,
                    pageObjectId=page_id,
                    thumbnailProperties_thumbnailSize="LARGE",
                )
                .execute()
            )
            return result.get("contentUrl")
        except HttpError as exc:
            logger.warning(
                "Could not fetch thumbnail for slide %d: %s", slide_index, exc
            )
            return None

    async def get_presentation_async(self, presentation_id: str) -> dict[str, Any]:
        """Async wrapper — runs the blocking call in a thread pool."""
        import asyncio

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.get_presentation, presentation_id)
