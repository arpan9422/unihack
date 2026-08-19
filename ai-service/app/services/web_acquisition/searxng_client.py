"""Async SearXNG client for web search.

Communicates with a self-hosted SearXNG instance over HTTP using the
JSON output format. No API key or credit-based search service required.

Configuration comes from environment variables:

- ``SEARXNG_URL`` — base URL of the SearXNG instance (e.g. ``http://localhost:8888``).
- ``SEARXNG_TIMEOUT`` — request timeout in seconds.

Error taxonomy:
- Timeouts   → :class:`WebAcquisitionTimeoutError` (transient)
- Connectivity failures → :class:`WebAcquisitionNetworkError` (transient)
- 401/403    → :class:`WebAcquisitionAuthError` (systemic)
- 429        → :class:`WebAcquisitionRateLimitError` (systemic)
- Other HTTP / malformed JSON → :class:`WebAcquisitionAPIError` (systemic)

Infrastructure failures are never converted into successful empty results.
"""
from __future__ import annotations

import logging
from typing import List, Optional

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


class SearXNGClient:
    """Async HTTP client for a SearXNG instance (JSON API)."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        """Initialize the client.

        Args:
            base_url: SearXNG base URL. Defaults to ``SEARXNG_URL`` setting.
            timeout: Request timeout in seconds. Defaults to ``SEARXNG_TIMEOUT``.
            client: Optional pre-configured httpx client (for testing).
        """
        settings = get_settings()
        self._base_url = (base_url or settings.searxng_url).rstrip("/")
        self._timeout = timeout if timeout is not None else settings.searxng_timeout
        if not self._base_url:
            raise WebAcquisitionConfigurationError(
                "SEARXNG_URL is not configured. Set SEARXNG_URL to the "
                "SearXNG instance base URL (e.g. http://localhost:8888)."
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
        engines: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """Execute a web search and return normalized results.

        Args:
            query: The search query text.
            max_results: Maximum number of results to return.
            timeout: Optional per-request timeout override.
            engines: Optional engine names to restrict the search to
                (e.g. ``["bing"]``). When provided these are sent as the
                SearXNG ``engines`` parameter, which prevents unreliable
                default engines from dominating the aggregated response.

        Returns:
            List of normalized SearchResult objects (may be empty when the
            engine legitimately returns no results).

        Raises:
            WebAcquisitionConfigurationError: SEARXNG_URL not configured.
            WebAcquisitionAuthError: SearXNG returned 401/403.
            WebAcquisitionRateLimitError: SearXNG returned 429.
            WebAcquisitionTimeoutError: Request timed out.
            WebAcquisitionNetworkError: Connection/network failure.
            WebAcquisitionAPIError: HTTP error or malformed JSON response.
        """
        params = {
            "q": query,
            "format": "json",
            "language": "en",
        }
        if engines:
            params["engines"] = ",".join(engines)

        client = await self._get_client()
        try:
            response = await client.get(
                f"{self._base_url}/search",
                params=params,
                timeout=timeout,
            )
        except httpx.TimeoutException as exc:
            raise WebAcquisitionTimeoutError(
                f"SearXNG request timed out for query '{query}': {exc}"
            ) from exc
        except httpx.TransportError as exc:
            raise WebAcquisitionNetworkError(
                f"SearXNG connection failed for query '{query}': {exc}"
            ) from exc

        if response.status_code == 401 or response.status_code == 403:
            raise WebAcquisitionAuthError(
                f"SearXNG returned HTTP {response.status_code} for query '{query}' "
                "(authentication/authorization failed)"
            )
        if response.status_code == 429:
            raise WebAcquisitionRateLimitError(
                f"SearXNG rate limit exceeded for query '{query}'"
            )
        if response.status_code >= 400:
            raise WebAcquisitionAPIError(
                f"SearXNG returned HTTP {response.status_code} for query '{query}': "
                f"{response.text[:500]}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise WebAcquisitionAPIError(
                f"SearXNG returned a malformed (non-JSON) response for query '{query}'"
            ) from exc

        return self._normalize_results(data, max_results=max_results)

    @staticmethod
    def _normalize_results(data: dict, *, max_results: int) -> List[SearchResult]:
        """Convert a SearXNG JSON payload into SearchResult objects.

        Empty results are a valid outcome (no results found) — this is NOT
        treated as an error.
        """
        raw_results = data.get("results") or []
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

            engine = item.get("engine")
            if isinstance(engine, list):
                engine = ",".join(str(e) for e in engine)

            results.append(
                SearchResult(
                    url=url,
                    title=item.get("title"),
                    description=item.get("content") or item.get("description"),
                    position=int(position) if position is not None else None,
                    category=item.get("category"),
                    source=engine,
                    extra={"score": item.get("score")},
                )
            )
            if len(results) >= max_results:
                break

        return results

    async def aclose(self) -> None:
        """Close the underlying httpx client (idempotent)."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None


_searxng_client: Optional[SearXNGClient] = None


def get_searxng_client() -> SearXNGClient:
    """Return the singleton SearXNGClient instance."""
    global _searxng_client
    if _searxng_client is None:
        _searxng_client = SearXNGClient()
    return _searxng_client


def shutdown_searxng_client() -> None:
    """Reset the singleton SearXNG client (used in tests/shutdown)."""
    global _searxng_client
    _searxng_client = None