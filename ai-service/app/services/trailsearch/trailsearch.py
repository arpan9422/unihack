"""TrailSearch — internal web retrieval orchestration layer.

TrailSearch coordinates web search/retrieval for the Source Discovery
stage. It is an in-repository library (NOT a separate service).

Responsibilities:

1. Receive search queries from Source Discovery.
2. Call SearXNG (through the provider-independent WebAcquisitionService).
3. Normalize results.
4. Deduplicate URLs.
5. Apply deterministic relevance/selection rules.
6. Preserve source position and provenance.
7. Respect ``max_results``.
8. Avoid duplicate searches via caching/reuse.
9. Return CandidateSource-compatible normalized results.

Design constraints:

- NO new AI ranking model.
- NO LLM calls.
- The existing ``CandidateSelector`` remains the deterministic selection
  layer; TrailSearch only orchestrates web retrieval.
"""
from __future__ import annotations

import logging
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.services.web_acquisition.models import SearchData, SearchResult
from app.services.web_acquisition.service import (
    WebAcquisitionService,
    get_web_acquisition_service,
)

logger = logging.getLogger(__name__)

_DEFAULT_CACHE_TTL_S = 300
_DEFAULT_MAX_RESULTS = 10
_CACHE_MAX_ENTRIES = 256


class TrailSearchError(Exception):
    """Base exception for TrailSearch orchestration errors."""


class TrailSearch:
    """Orchestrates web search/retrieval for Source Discovery.

    Use ``get_trail_search()`` for the singleton instance.
    """

    def __init__(
        self,
        web_acquisition: Optional[WebAcquisitionService] = None,
        *,
        cache_ttl_s: int = _DEFAULT_CACHE_TTL_S,
        max_results: int = _DEFAULT_MAX_RESULTS,
    ) -> None:
        """Initialize TrailSearch.

        Args:
            web_acquisition: Optional WebAcquisitionService (for testing).
            cache_ttl_s: Cache TTL in seconds for repeated queries.
            max_results: Default maximum results per query.
        """
        self._web_acquisition = web_acquisition
        self._cache_ttl_s = cache_ttl_s
        self._max_results = max_results
        # query key -> (expires_at, results)
        self._cache: Dict[Tuple[str, Optional[str], int], Tuple[float, List[SearchResult]]] = {}

    def _get_web_acquisition(self) -> WebAcquisitionService:
        if self._web_acquisition is None:
            self._web_acquisition = get_web_acquisition_service()
        return self._web_acquisition

    async def search(
        self,
        query: str,
        *,
        source_type: Optional[str] = None,
        max_results: Optional[int] = None,
        timeout: Optional[int] = None,
        engines: Optional[List[str]] = None,
    ) -> List[SearchResult]:
        """Execute a search query through SearXNG and normalize results.

        Args:
            query: The search query text.
            source_type: Preferred source type hint (used for caching key).
            max_results: Maximum results to return (default: configured max).
            timeout: Request timeout in seconds.
            engines: Optional engine names to restrict the search to
                (e.g. ``["bing"]``). When provided, the request is restricted
                to those engines so unreliable default engines cannot dominate
                the aggregated response.

        Returns:
            List of normalized, deduplicated, ranked SearchResult objects.

        Raises:
            TrailSearchError: On systemic provider failure. Transient provider
                errors (timeout/network) are re-raised as their original type
                so callers can apply their own retry semantics.
        """
        limit = max_results if max_results is not None else self._max_results
        cache_key = (query.strip(), source_type, limit)

        cached = self._get_cached(cache_key)
        if cached is not None:
            logger.debug("TrailSearch cache hit for query '%s'", query)
            return cached

        service = self._get_web_acquisition()
        try:
            search_data = await service.search(
                query,
                source_types=["web"],
                limit=limit,
                timeout=timeout,
                engines=engines,
            )
        except Exception as exc:
            logger.warning("TrailSearch search failed for '%s': %s", query, exc)
            raise

        normalized = self._normalize(search_data, limit=limit)
        deduplicated = self._deduplicate(normalized)
        ranked = self._rank(deduplicated)[:limit]

        self._store_cache(cache_key, ranked)
        return ranked

    # ------------------------------------------------------------------
    # Normalization / selection helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize(search_data: Optional[SearchData], *, limit: int) -> List[SearchResult]:
        """Normalize provider results into a flat SearchResult list."""
        if search_data is None:
            return []

        results: List[SearchResult] = []
        for source in (search_data.web, search_data.news, search_data.images):
            if source:
                results.extend(source)
            if len(results) >= limit:
                break
        return results[:limit]

    @staticmethod
    def _deduplicate(results: List[SearchResult]) -> List[SearchResult]:
        """Deduplicate results by normalized URL (preserves order)."""
        seen: set = set()
        deduplicated: List[SearchResult] = []
        for result in results:
            normalized = _normalize_url_key(result.url)
            if normalized in seen:
                continue
            seen.add(normalized)
            deduplicated.append(result)
        return deduplicated

    @staticmethod
    def _rank(results: List[SearchResult]) -> List[SearchResult]:
        """Apply deterministic position-based relevance ordering.

        Results with a lower position (higher rank) are preferred. Results
        without a position are scored 0.5 and appended after positioned
        results, preserving their original relative order.
        """
        if not results:
            return results

        positioned = [r for r in results if r.position is not None]
        unpositioned = [r for r in results if r.position is None]

        positioned.sort(key=lambda r: r.position)
        return positioned + unpositioned

    # ------------------------------------------------------------------
    # Cache helpers
    # ------------------------------------------------------------------

    def _get_cached(self, key: Tuple[str, Optional[str], int]) -> Optional[List[SearchResult]]:
        entry = self._cache.get(key)
        if entry is None:
            return None
        expires_at, results = entry
        if time.monotonic() > expires_at:
            self._cache.pop(key, None)
            return None
        return results

    def _store_cache(
        self,
        key: Tuple[str, Optional[str], int],
        results: List[SearchResult],
    ) -> None:
        # Bound the cache size to avoid unbounded growth.
        if len(self._cache) >= _CACHE_MAX_ENTRIES:
            try:
                oldest_key = min(self._cache, key=lambda k: self._cache[k][0])
                self._cache.pop(oldest_key, None)
            except ValueError:
                pass
        self._cache[key] = (time.monotonic() + self._cache_ttl_s, results)

    def clear_cache(self) -> None:
        """Clear the in-memory query cache."""
        self._cache.clear()


def _normalize_url_key(url: str) -> str:
    """Produce a canonical key for URL deduplication.

    Lowercases scheme/host, strips default ports, and drops fragments and
    trailing slashes on the path.
    """
    try:
        parsed = urlparse(url)
        scheme = (parsed.scheme or "http").lower()
        host = (parsed.hostname or "").lower()
        port = ""
        if parsed.port:
            default_port = "443" if scheme == "https" else "80"
            if str(parsed.port) != default_port:
                port = f":{parsed.port}"
        path = parsed.path.rstrip("/") or "/"
        return f"{scheme}://{host}{port}{path}"
    except Exception:
        return url


_trail_search: Optional[TrailSearch] = None


def get_trail_search() -> TrailSearch:
    """Return the singleton TrailSearch instance."""
    global _trail_search
    if _trail_search is None:
        _trail_search = TrailSearch()
    return _trail_search


def shutdown_trail_search() -> None:
    """Reset the singleton TrailSearch instance (used in tests/shutdown)."""
    global _trail_search
    _trail_search = None