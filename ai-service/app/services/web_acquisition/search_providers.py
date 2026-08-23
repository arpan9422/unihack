"""Pluggable search provider abstraction.

Firecrawl is the ONLY search backend. SearXNG has been removed.

Provider:
- ``firecrawl`` (sole provider) — delegates to :class:`FirecrawlSearchClient`.

Provider selection is driven by the ``SEARCH_PROVIDER`` setting (default:
``firecrawl``).
"""
from __future__ import annotations

import abc
import logging
from typing import List, Optional

from app.core.config import get_settings
from app.services.web_acquisition.firecrawl_client import FirecrawlSearchClient, get_firecrawl_client
from app.services.web_acquisition.models import SearchResult

logger = logging.getLogger(__name__)

_PROVIDERS = {}


class SearchProvider(abc.ABC):
    """Stable async search interface shared by all providers."""

    name: str = "abstract"

    @abc.abstractmethod
    async def search(
        self,
        query: str,
        *,
        max_results: int = 10,
        timeout: Optional[float] = None,
        engines: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """Execute a search and return normalised SearchResult objects.

        Args:
            query: The search query text.
            max_results: Maximum number of results to return.
            timeout: Optional per-request timeout override.
            engines: Ignored — kept for interface compatibility with legacy
                callers. Firecrawl does not support engine selection.
        """


class FirecrawlSearchProvider(SearchProvider):
    """Primary (and only) search provider backed by the Firecrawl Search API.

    On error the provider logs a warning and returns an empty list so the
    pipeline degrades gracefully rather than crashing.
    """

    name = "firecrawl"

    def __init__(self, client: Optional[FirecrawlSearchClient] = None) -> None:
        self._client = client

    def _get_client(self) -> FirecrawlSearchClient:
        if self._client is None:
            self._client = get_firecrawl_client()
        return self._client

    async def search(
        self,
        query: str,
        *,
        max_results: int = 10,
        timeout: Optional[float] = None,
        engines: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """Search via Firecrawl. Returns [] on any error."""
        try:
            results = await self._get_client().search(
                query,
                max_results=max_results,
                timeout=timeout,
            )
            logger.info("FIRECRAWL SEARCH: '%s' returned %d results", query, len(results))
            for i, res in enumerate(results):
                logger.debug("  [%d] %s - %s", i+1, res.title, res.url)
            return results
        except Exception as exc:
            logger.warning(
                "Firecrawl search failed for query '%s': %s — returning empty results",
                query,
                exc,
            )
            return []


def get_search_provider(name: Optional[str] = None) -> SearchProvider:
    """Return the configured search provider singleton.

    Args:
        name: Ignored.

    Returns:
        The :class:`FirecrawlSearchProvider` singleton.
    """
    global _PROVIDERS
    
    # We strictly force Firecrawl here to bypass any stale "jina" environment 
    # variables that might be stuck in the parent Uvicorn process's OS environ.
    provider = _PROVIDERS.get("firecrawl")
    if provider is None:
        provider = FirecrawlSearchProvider()
        _PROVIDERS["firecrawl"] = provider
    return provider


def shutdown_search_providers() -> None:
    """Reset all provider singletons (used in tests/shutdown)."""
    global _PROVIDERS
    _PROVIDERS = {}