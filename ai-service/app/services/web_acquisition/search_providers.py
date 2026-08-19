"""Pluggable search provider abstraction.

Different search backends are normalized behind a single async ``search()``
contract that returns the existing :class:`SearchResult` list. Source
Discovery depends only on this abstraction (through
:class:`WebAcquisitionService`) — never on Jina or SearXNG directly.

Providers:
- ``jina``    (default/primary) — delegates to :class:`JinaClient`.
- ``searxng`` (optional/local)  — delegates to :class:`SearXNGClient`.

Provider selection is driven by the ``SEARCH_PROVIDER`` setting. There is
no automatic fallback behavior.
"""
from __future__ import annotations

import abc
import logging
from typing import List, Optional

from app.core.config import get_settings
from app.services.web_acquisition.jina_client import JinaClient, get_jina_client
from app.services.web_acquisition.models import SearchResult
from app.services.web_acquisition.searxng_client import SearXNGClient, get_searxng_client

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
        """Execute a search and return normalized SearchResult objects.

        Args:
            query: The search query text.
            max_results: Maximum number of results to return.
            timeout: Optional per-request timeout override.
            engines: Optional engine names to restrict the search to. This
                is a SearXNG-specific concern; providers that do not support
                engine selection ignore it.
        """


class JinaSearchProvider(SearchProvider):
    """Primary search provider backed by the Jina Search API with instant SearXNG fallback."""

    name = "jina"

    def __init__(self, client: Optional[JinaClient] = None) -> None:
        """Initialize the provider.

        Args:
            client: Optional JinaClient (for testing).
        """
        self._client = client
        self._jina_disabled_until: float = 0.0

    def _get_client(self) -> JinaClient:
        if self._client is None:
            self._client = get_jina_client()
        return self._client

    async def search(
        self,
        query: str,
        *,
        max_results: int = 10,
        timeout: Optional[float] = None,
        engines: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """Search via Jina with automatic, fast SearXNG fallback if out of balance or unavailable."""
        import time
        now = time.monotonic()
        active_engines = engines or ["duckduckgo", "brave"]
        if now < self._jina_disabled_until:
            # Jina known to be out of balance / disabled; route directly to SearXNG
            try:
                searxng = get_searxng_client()
                return await searxng.search(query, max_results=max_results, timeout=timeout, engines=active_engines)
            except Exception as sx_err:
                logger.warning("SearXNG search failed: %s", sx_err)
                return []

        try:
            return await self._get_client().search(
                query,
                max_results=max_results,
                timeout=timeout,
            )
        except Exception as exc:
            err_msg = str(exc).lower()
            if "402" in err_msg or "insufficient" in err_msg or "balance" in err_msg or "payment" in err_msg:
                logger.warning("Jina search unavailable (%s), routing to SearXNG for next 5m", exc)
                self._jina_disabled_until = time.monotonic() + 300.0
                try:
                    searxng = get_searxng_client()
                    return await searxng.search(query, max_results=max_results, timeout=timeout, engines=active_engines)
                except Exception as sx_err:
                    logger.warning("SearXNG fallback also failed: %s", sx_err)
            raise


class SearXNGSearchProvider(SearchProvider):
    """Optional/local provider backed by the self-hosted SearXNG instance."""

    name = "searxng"

    def __init__(self, client: Optional[SearXNGClient] = None) -> None:
        """Initialize the provider.

        Args:
            client: Optional SearXNGClient (for testing).
        """
        self._client = client

    def _get_client(self) -> SearXNGClient:
        if self._client is None:
            self._client = get_searxng_client()
        return self._client

    async def search(
        self,
        query: str,
        *,
        max_results: int = 10,
        timeout: Optional[float] = None,
        engines: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """Search via SearXNG, preserving the existing ``engines`` behavior."""
        return await self._get_client().search(
            query,
            max_results=max_results,
            timeout=timeout,
            engines=engines,
        )


def get_search_provider(name: Optional[str] = None) -> SearchProvider:
    """Return the configured search provider singleton.

    Args:
        name: Optional provider name override (e.g. for tests). When None,
            the ``SEARCH_PROVIDER`` setting selects the provider (default:
            ``jina``).

    Returns:
        The requested SearchProvider instance.

    Raises:
        ValueError: The provider name is not one of the known providers.
    """
    global _PROVIDERS
    provider_name = (name or get_settings().search_provider or "jina").strip().lower()
    if not provider_name:
        provider_name = "jina"

    provider = _PROVIDERS.get(provider_name)
    if provider is None:
        if provider_name == "jina":
            provider = JinaSearchProvider()
        elif provider_name == "searxng":
            provider = SearXNGSearchProvider()
        else:
            raise ValueError(f"Unknown search provider: '{provider_name}'")
        _PROVIDERS[provider_name] = provider
    return provider


def shutdown_search_providers() -> None:
    """Reset all provider singletons (used in tests/shutdown)."""
    global _PROVIDERS
    _PROVIDERS = {}