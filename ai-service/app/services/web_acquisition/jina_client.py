"""Async Jina Search client.

Communicates with the Jina Search API over HTTP using the existing httpx
dependency. Jina Search is the PRIMARY search provider; SearXNG remains
available as an optional/local provider.

Configuration comes from environment variables:

- ``JINA_API_KEY`` — API key for the Jina Search API (required).
- ``JINA_SEARCH_URL`` — base URL of the Jina Search API (default: ``https://s.jina.ai``).
- ``JINA_TIMEOUT`` — request timeout in seconds.

Error taxonomy (identical to :class:`SearXNGClient`):
- Timeouts   → :class:`WebAcquisitionTimeoutError` (transient)
- Connectivity failures → :class:`WebAcquisitionNetworkError` (transient)
- 401/403    → :class:`WebAcquisitionAuthError` (systemic)
- 429        → :class:`WebAcquisitionRateLimitError` (systemic)
- Other HTTP / malformed JSON → :class:`WebAcquisitionAPIError` (systemic)

Infrastructure failures are never converted into successful empty results.
The API key is never logged.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.services.web_acquisition.errors import (
    WebAcquisitionAPIError,
    WebAcquisitionAuthError,
    WebAcquisitionConfigurationError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)
from app.services.web_acquisition.models import SearchResult

logger = logging.getLogger(__name__)


class JinaClient:
    """Async HTTP client for the Jina Search API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        """Initialize the client.

        Args:
            api_key: Jina Search API key. Defaults to ``JINA_API_KEY`` setting.
            base_url: Jina Search base URL. Defaults to ``JINA_SEARCH_URL``.
            timeout: Request timeout in seconds. Defaults to ``JINA_TIMEOUT``.
            client: Optional pre-configured httpx client (for testing).
        """
        settings = get_settings()
        self._api_key = api_key if api_key is not None else settings.jina_api_key
        self._base_url = (base_url or settings.jina_search_url).rstrip("/")
        self._timeout = timeout if timeout is not None else settings.jina_timeout
        if not self._api_key:
            raise WebAcquisitionConfigurationError(
                "JINA_API_KEY is not configured. Set JINA_API_KEY to your "
                "Jina Search API key (https://jina.ai)."
            )
        self._client = client

    async def _get_client(self) -> httpx.AsyncClient:
        """Return the httpx client, lazily creating one if needed."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout),
                headers={"Accept": "application/json"},
            )
        return self._client

    async def search(
        self,
        query: str,
        *,
        max_results: int = 10,
        timeout: Optional[float] = None,
    ) -> List[SearchResult]:
        """Execute a web search and return normalized results.

        Args:
            query: The search query text.
            max_results: Maximum number of results to return.
            timeout: Optional per-request timeout override.

        Returns:
            List of normalized SearchResult objects (may be empty when the
            API legitimately returns no results).

        Raises:
            WebAcquisitionConfigurationError: JINA_API_KEY not configured.
            WebAcquisitionAuthError: Jina returned 401/403.
            WebAcquisitionRateLimitError: Jina returned 429.
            WebAcquisitionTimeoutError: Request timed out.
            WebAcquisitionNetworkError: Connection/network failure.
            WebAcquisitionAPIError: HTTP error or malformed JSON response.
        """
        client = await self._get_client()
        url = f"{self._base_url}/{quote(query, safe='')}"
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

        try:
            response = await client.get(url, headers=headers, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise WebAcquisitionTimeoutError(
                f"Jina Search request timed out for query '{query}': {exc}"
            ) from exc
        except httpx.TransportError as exc:
            raise WebAcquisitionNetworkError(
                f"Jina Search connection failed for query '{query}': {exc}"
            ) from exc

        if response.status_code == 401 or response.status_code == 403:
            raise WebAcquisitionAuthError(
                f"Jina Search returned HTTP {response.status_code} for query '{query}' "
                "(authentication/authorization failed)"
            )
        if response.status_code == 429:
            raise WebAcquisitionRateLimitError(
                f"Jina Search rate limit exceeded for query '{query}'"
            )
        if response.status_code >= 400:
            raise WebAcquisitionAPIError(
                f"Jina Search returned HTTP {response.status_code} for query '{query}': "
                f"{response.text[:500]}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise WebAcquisitionAPIError(
                f"Jina Search returned a malformed (non-JSON) response for query '{query}'"
            ) from exc

        return self._normalize_results(data, max_results=max_results)

    @staticmethod
    def _normalize_results(data: Any, *, max_results: int) -> List[SearchResult]:
        """Convert a Jina Search payload into SearchResult objects.

        Normalization is defensive: the exact response shape may vary. The
        top-level list is read from ``data`` / ``results`` (or a bare list).
        Individual items are skipped when they are malformed or lack a URL.

        Empty results are a valid outcome (no results found) — this is NOT
        treated as an error.
        """
        raw_results: Any = data.get("data") if isinstance(data, dict) else data
        if isinstance(raw_results, dict):
            raw_results = raw_results.get("results") or raw_results.get("data")
        if not raw_results:
            return []

        results: List[SearchResult] = []
        for index, item in enumerate(raw_results):
            if not isinstance(item, dict):
                continue
            url = (item.get("url") or "").strip()
            if not url:
                continue

            position = item.get("position")
            if position is None:
                position = index + 1

            extra: Dict[str, Any] = {"engine": "jina"}
            if item.get("score") is not None:
                extra["score"] = item["score"]

            results.append(
                SearchResult(
                    url=url,
                    title=item.get("title") or item.get("name"),
                    description=(
                        item.get("description")
                        or item.get("content")
                        or item.get("snippet")
                    ),
                    position=int(position) if position is not None else None,
                    category=item.get("category"),
                    source=item.get("source") or "jina",
                    extra=extra,
                )
            )
            if len(results) >= max_results:
                break

        return results

    async def scrape_url(
        self,
        url: str,
        *,
        timeout: Optional[float] = None,
    ) -> "ScrapeResult":
        """Extract a webpage as clean Markdown using Jina Reader (r.jina.ai).

        Bypasses anti-bot challenges and returns structured markdown text.
        """
        from app.services.web_acquisition.models import ScrapeMetadata, ScrapeResult

        client = await self._get_client()
        reader_url = f"https://r.jina.ai/{url}"
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "X-Return-Format": "markdown",
        }

        try:
            response = await client.get(reader_url, headers=headers, timeout=timeout or self._timeout)
            if response.status_code == 402:
                # API key out of credits: retry with free public reader (no auth header)
                free_headers = {"Accept": "application/json", "X-Return-Format": "markdown"}
                response = await client.get(reader_url, headers=free_headers, timeout=timeout or self._timeout)
        except Exception as exc:
            return ScrapeResult(
                url=url,
                success=False,
                error=f"Jina Reader request failed: {exc}",
            )

        if response.status_code >= 400:
            return ScrapeResult(
                url=url,
                success=False,
                error=f"Jina Reader returned HTTP {response.status_code}",
                metadata=ScrapeMetadata(status_code=response.status_code),
            )

        title = None
        markdown = None
        try:
            data = response.json()
            if isinstance(data, dict):
                inner = data.get("data") if isinstance(data.get("data"), dict) else data
                title = inner.get("title")
                markdown = inner.get("content") or inner.get("markdown")
        except Exception:
            markdown = response.text

        if not markdown or len(markdown.strip()) == 0:
            return ScrapeResult(
                url=url,
                success=False,
                error="Jina Reader returned empty content",
            )

        return ScrapeResult(
            url=url,
            markdown=markdown,
            success=True,
            metadata=ScrapeMetadata(
                title=title,
                status_code=response.status_code,
                source_url=url,
                extra={"acquisition_method": "jina_reader"},
            ),
        )

    async def aclose(self) -> None:
        """Close the underlying httpx client (idempotent)."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None


_jina_client: Optional[JinaClient] = None


def get_jina_client() -> JinaClient:
    """Return the singleton JinaClient instance."""
    global _jina_client
    if _jina_client is None:
        _jina_client = JinaClient()
    return _jina_client


def shutdown_jina_client() -> None:
    """Reset the singleton Jina client (used in tests/shutdown)."""
    global _jina_client
    _jina_client = None