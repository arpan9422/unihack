"""Firecrawl Search API client.

Uses the Firecrawl ``/search`` endpoint to return web search results
normalized to the existing :class:`SearchResult` contract.

The Firecrawl Python SDK is used under the hood with ``async_`` wrappers
so that the rest of the pipeline stays fully async.

Environment variables consumed:
- ``FIRECRAWL_API_KEY``  (required)
- ``FIRECRAWL_TIMEOUT``  (optional, default 30 s)
"""
from __future__ import annotations

import logging
from typing import List, Optional

from app.core.config import get_settings
from app.services.web_acquisition.models import SearchResult

logger = logging.getLogger(__name__)


class FirecrawlSearchClient:
    """Thin async wrapper around the Firecrawl search endpoint.

    The Firecrawl Python SDK (``firecrawl-py``) only exposes synchronous
    methods.  We call them in a thread-pool executor so the caller never
    blocks the event loop.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> None:
        """Initialise the client.

        Args:
            api_key: Firecrawl API key.  Defaults to ``FIRECRAWL_API_KEY``.
            timeout: Request timeout in seconds.  Defaults to
                ``FIRECRAWL_TIMEOUT`` (30 s).
        """
        settings = get_settings()
        self._api_key = api_key or settings.firecrawl_api_key
        self._timeout = timeout or settings.firecrawl_timeout
        self._sdk_client = None

    def _get_sdk(self):
        """Lazily initialise the Firecrawl SDK client."""
        if self._sdk_client is None:
            from firecrawl import FirecrawlApp  # type: ignore[import]
            self._sdk_client = FirecrawlApp(api_key=self._api_key)
        return self._sdk_client

    async def search(
        self,
        query: str,
        *,
        max_results: int = 10,
        timeout: Optional[float] = None,
    ) -> List[SearchResult]:
        """Search via Firecrawl and return normalised results.

        Args:
            query: Search query string.
            max_results: Maximum results to return (passed as ``limit``).
            timeout: Per-request timeout override (unused – the SDK manages
                its own connection pool; kept for interface compatibility).

        Returns:
            List of :class:`SearchResult` objects.
        """
        import asyncio

        loop = asyncio.get_event_loop()
        raw = await loop.run_in_executor(None, self._call_sdk, query, max_results)
        return self._normalize(raw)

    def _call_sdk(self, query: str, limit: int) -> list:
        """Blocking SDK call executed in a thread-pool executor."""
        sdk = self._get_sdk()
        try:
            result = sdk.search(query, limit=limit)
            # SDK v2 returns a SearchData Pydantic model with a .web attribute
            if hasattr(result, "web") and result.web:
                return list(result.web)
            # Older SDK versions may return a list or dict
            if hasattr(result, "data"):
                return result.data or []
            if isinstance(result, list):
                return result
            if isinstance(result, dict):
                return result.get("data") or result.get("web") or []
            return []
        except Exception as exc:
            logger.error("Firecrawl SDK search error for query '%s': %s", query, exc)
            raise

    async def scrape(
        self,
        url: str,
        *,
        formats: Optional[List[str]] = None,
        timeout: Optional[float] = None,
    ) -> dict:
        """Scrape a URL via Firecrawl.

        Args:
            url: The URL to scrape.
            formats: Desired formats (e.g. ['markdown']).
            timeout: Timeout.

        Returns:
            The scrape result dict from the SDK.
        """
        import asyncio

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._call_sdk_scrape, url, formats)

    def _call_sdk_scrape(self, url: str, formats: Optional[List[str]] = None) -> dict:
        """Blocking SDK call executed in a thread-pool executor."""
        sdk = self._get_sdk()
        try:
            kwargs = {}
            if formats:
                kwargs["formats"] = formats
            
            result = sdk.scrape_url(url, **kwargs)
            # The SDK might return an object or dict. Normalise to dict.
            if hasattr(result, "model_dump"):
                return result.model_dump()
            elif hasattr(result, "dict"):
                return result.dict()
            return result
        except Exception as exc:
            logger.error("Firecrawl SDK scrape error for url '%s': %s", url, exc)
            raise

    @staticmethod
    def _normalize(raw_results: list) -> List[SearchResult]:
        """Map Firecrawl result objects/dicts to ``SearchResult`` objects."""
        normalized: List[SearchResult] = []
        for i, item in enumerate(raw_results or [], start=1):
            # Handle SDK SearchResultWeb objects (have .url attribute)
            if hasattr(item, "url"):
                url = item.url or ""
                title = getattr(item, "title", None)
                description = getattr(item, "description", None)
                position = getattr(item, "position", None) or i
                extra = {}
            elif isinstance(item, dict):
                url = item.get("url") or ""
                title = item.get("title")
                description = item.get("description") or item.get("snippet")
                position = item.get("position") or i
                extra = {k: v for k, v in item.items() if k not in ("url", "title", "description", "snippet", "position")}
            else:
                continue
            if not url:
                continue
            normalized.append(
                SearchResult(
                    url=url,
                    title=title,
                    description=description,
                    position=position,
                    source="firecrawl",
                    extra=extra,
                )
            )
        return normalized


_firecrawl_client: Optional[FirecrawlSearchClient] = None


def get_firecrawl_client() -> FirecrawlSearchClient:
    """Return the module-level Firecrawl client singleton."""
    global _firecrawl_client
    if _firecrawl_client is None:
        _firecrawl_client = FirecrawlSearchClient()
    return _firecrawl_client
