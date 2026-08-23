"""Source Discovery search executor.

Executes a validated DiscoveryPlan through TrailSearch (which orchestrates
SearXNG search) and produces CandidateSource objects.

Architecture::

    DiscoveryPlan
        ↓
    SearchExecutor.execute_plan()
        ↓
    TrailSearch (orchestration) → WebAcquisitionService → SearXNG
        ↓
    URL normalization + deduplication
        ↓
    CandidateSource[]

This module:
- Accepts a validated DiscoveryPlan
- Executes queries through TrailSearch
- Processes queries by priority (lower value = higher priority)
- Converts search results to CandidateSource
- Normalizes URLs using the existing URL normalizer
- Deduplicates candidates by normalized URL
- Respects DiscoveryPlan.max_sources
- Does NOT implement retry logic (TrailSearch/provider owns retries)
- Does NOT add duplicate Langfuse observations (WebAcquisitionService already emits them)
"""
from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse, urlunparse

from app.modules.source_discovery.models import (
    CandidateSource,
    DiscoveryMethod,
    ProductContext,
    SourceType,
)
from app.modules.source_discovery.selector import (
    build_brand_domains,
    is_brand_domain,
)
from app.modules.source_discovery.strategy import (
    DiscoveryPlan,
    QueryPriority,
    validate_discovery_plan,
)
from app.modules.source_discovery.url_normalizer import (
    InvalidSourceUrlError,
    normalize_source_url,
)
from app.services.trailsearch.trailsearch import (
    TrailSearch,
    get_trail_search,
)
from app.services.web_acquisition.errors import (
    WebAcquisitionAPIError,
    WebAcquisitionAuthError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)
from app.services.web_acquisition.models import SearchResult

logger = logging.getLogger(__name__)


class SearchExecutionError(Exception):
    """Base exception for search execution errors."""


# Minimum relevance threshold below which a result must share query terms
# to be considered for selection (except brand/manufacturer sources).
_MIN_RELEVANCE_WITHOUT_CONTENT_MATCH = 0.4

# Deterministic relevance boost for results whose content matches query terms.
_CONTENT_MATCH_BOOST = 0.15

# Tracking/attribution query parameters stripped before URL normalization so
# the same resource reached via different tracking links deduplicates.
_TRACKING_PARAMS = frozenset({
    "ref",
    "referrer",
    "cid",
    "ocid",
    "icid",
    "cmpid",
    "gclid",
    "dclid",
    "fbclid",
    "igshid",
    "msclkid",
    "twclid",
    "ttclid",
    "yclid",
    "gbraid",
    "wbraid",
    "spm",
    "scm",
    "s_kwcid",
    "mkt_tok",
})

_TRACKING_PARAM_PREFIXES = ("utm_", "mc_", "mtm_", "pk_")


def _strip_tracking_params(url: str) -> str:
    """Strip common tracking parameters from a URL before normalization.

    Removes attribution/tracking query parameters (utm_*, fbclid, gclid,
    ref, etc.) so the same page reached via different tracking links
    deduplicates to a single canonical URL.

    Args:
        url: The raw result URL.

    Returns:
        The URL with tracking parameters removed.
    """
    try:
        parsed = urlparse(url)
    except Exception:
        return url

    if not parsed.query:
        return url

    keep = []
    for pair in parsed.query.split("&"):
        if not pair:
            continue
        key = pair.split("=", 1)[0].rstrip("*[]").lower()
        if key in _TRACKING_PARAMS or key.startswith(_TRACKING_PARAM_PREFIXES):
            continue
        keep.append(pair)

    return urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path,
        parsed.params,
        "&".join(keep),
        parsed.fragment,
    ))


class SearchExecutor:
    """Executes a DiscoveryPlan through TrailSearch/Firecrawl.

    Use ``get_search_executor()`` to get the singleton instance.
    """

    def __init__(self, trail_search: Optional[TrailSearch] = None) -> None:
        self._trail_search = trail_search

    async def execute_plan(
        self,
        plan: DiscoveryPlan,
        *,
        product_context: Optional[ProductContext] = None,
    ) -> List[CandidateSource]:
        """Execute a validated DiscoveryPlan and return discovered sources.

        Queries are executed concurrently with bounded concurrency (max 4).
        Results are normalized, deduplicated, and limited by max_sources in priority order.

        Args:
            plan: A validated DiscoveryPlan.
            product_context: Optional ProductContext used to recognize
                brand/manufacturer domains when classifying OFFICIAL results.

        Returns:
            List of CandidateSource objects, ordered by query priority.

        Raises:
            SearchExecutionError: If a systemic error occurs (e.g., auth failure).
        """
        # Validate the plan
        validate_discovery_plan(plan)

        # Build brand/manufacturer domains for official classification
        brand_domains = build_brand_domains(product_context)

        # Sort queries by priority (lower value = higher priority)
        sorted_queries = sorted(plan.queries, key=lambda q: q.priority.value)

        # Bounded concurrency: max 4 concurrent search queries
        semaphore = asyncio.Semaphore(4)

        async def _execute_single_query_isolated(q: 'DiscoveryQuery') -> List[CandidateSource]:
            async with semaphore:
                try:
                    # Execute single query with thread-safe seen_urls set for this query
                    query_seen_urls: Set[str] = set()
                    return await self._execute_query(
                        query=q,
                        source_types=plan.source_types,
                        seen_urls=query_seen_urls,
                        max_sources=plan.max_sources,
                        brand_domains=brand_domains,
                        product_context=product_context,
                    )
                except (WebAcquisitionAuthError, WebAcquisitionRateLimitError, WebAcquisitionAPIError) as exc:
                    raise SearchExecutionError(
                        f"Systemic error executing query '{q.query}': {exc}"
                    ) from exc
                except (WebAcquisitionTimeoutError, WebAcquisitionNetworkError) as exc:
                    logger.warning("Query '%s' failed with transient error: %s", q.query, exc)
                    return []
                except Exception as exc:
                    logger.warning("Query '%s' failed with unexpected error: %s", q.query, exc)
                    return []

        # Execute queries concurrently
        tasks = [_execute_single_query_isolated(q) for q in sorted_queries]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Collect and deduplicate candidates strictly preserving query priority order
        seen_urls: Set[str] = set()
        candidates: List[CandidateSource] = []

        for idx, res in enumerate(results):
            if isinstance(res, Exception):
                if isinstance(res, SearchExecutionError):
                    raise res
                continue

            for cand in res:
                if cand.url not in seen_urls and len(candidates) < plan.max_sources:
                    seen_urls.add(cand.url)
                    candidates.append(cand)

        return candidates

    async def _execute_query(
        self,
        query: 'DiscoveryQuery',
        source_types: List[SourceType],
        seen_urls: Set[str],
        max_sources: int,
        brand_domains: Set[str],
        product_context: Optional[ProductContext] = None,
    ) -> List[CandidateSource]:
        """Execute a single query and return discovered sources.

        Args:
            query: The DiscoveryQuery to execute.
            source_types: Allowed source types for filtering.
            seen_urls: Set of already-seen normalized URLs.
            max_sources: Plan-level maximum sources (pass-through for limit).
            brand_domains: Brand/manufacturer domains for OFFICIAL classification.

        Returns:
            List of CandidateSource objects.
        """
        # Get TrailSearch instance
        if self._trail_search is None:
            trail_search = get_trail_search()
        else:
            trail_search = self._trail_search

        # Execute search through TrailSearch (orchestrated via the configured
        # SearchProvider)
        results = await trail_search.search(
            query=query.query,
            source_type=query.source_type.value,
            max_results=max_sources,
        )

        # --- NEW LLM RELEVANCE FILTER ---
        if product_context and results:
            from app.modules.source_discovery.relevance import RelevanceFilter
            from app.services.llm import get_llm_service
            
            relevance_filter = RelevanceFilter(get_llm_service())
            relevant_urls_list = await relevance_filter.filter(results, product_context)
            relevant_urls = set(relevant_urls_list)
            
            # Keep only the results that the LLM approved
            results = [r for r in results if r.url in relevant_urls]

        # Convert to CandidateSource
        candidates: List[CandidateSource] = []

        for result in results:
            candidate = self._convert_result(
                result=result,
                query=query,
                source_types=source_types,
                seen_urls=seen_urls,
                brand_domains=brand_domains,
                product_context=product_context,
            )
            if candidate is not None:
                candidates.append(candidate)

        return candidates

    def _convert_result(
        self,
        result: SearchResult,
        query: 'DiscoveryQuery',
        source_types: List[SourceType],
        seen_urls: Set[str],
        brand_domains: Set[str],
        product_context: Optional[ProductContext] = None,
    ) -> Optional[CandidateSource]:
        """Convert a normalized search result to a CandidateSource.

        Args:
            result: The SearchResult to convert.
            query: The originating DiscoveryQuery.
            source_types: Allowed source types for filtering.
            seen_urls: Set of already-seen normalized URLs.
            brand_domains: Brand/manufacturer domains for OFFICIAL classification.

        Returns:
            CandidateSource if valid, None if URL is invalid or already seen.
        """
        # Normalize URL (tracking parameters are stripped first so the same
        # resource reached via different attribution links deduplicates).
        try:
            normalized_url = normalize_source_url(_strip_tracking_params(result.url))
        except InvalidSourceUrlError:
            logger.debug("Discarding invalid URL: %s", result.url)
            return None

        # Check for duplicates
        if normalized_url in seen_urls:
            return None
        seen_urls.add(normalized_url)

        # Extract domain
        domain = None
        try:
            parsed = urlparse(normalized_url)
            domain = parsed.hostname
        except Exception:
            pass

        # Determine source type
        source_type = self._determine_source_type(
            result,
            query,
            source_types,
            domain=domain,
            brand_domains=brand_domains,
        )

        # Calculate relevance score
        relevance_score = self._calculate_relevance(result, query)

        # Generic relevance gate: discard results that rank far down AND share
        # no terms with the query AND are not brand/manufacturer sources.
        if (
            source_type != SourceType.OFFICIAL
            and not is_brand_domain(domain, brand_domains)
            and relevance_score < _MIN_RELEVANCE_WITHOUT_CONTENT_MATCH
            and not self._has_query_overlap(result, query)
        ):
            logger.debug(
                "Discarding low-relevance result (no query overlap): %s", result.url
            )
            return None

        # [REMOVED] The old hardcoded _has_product_overlap gate has been replaced
        # by the batch LLM RelevanceFilter which already pre-filtered the results list.


        # Build metadata
        metadata: Dict = {
            "query": query.query,
            "query_purpose": query.purpose,
            "query_priority": query.priority.value,
            "original_url": result.url,
        }
        if result.description:
            metadata["description"] = result.description
        if result.position is not None:
            metadata["position"] = result.position
        if result.category:
            metadata["category"] = result.category
        if result.source:
            metadata["source"] = result.source

        return CandidateSource(
            url=normalized_url,
            source_type=source_type,
            title=result.title,
            domain=domain,
            relevance_score=relevance_score,
            discovery_method=DiscoveryMethod.SEARCH,
            metadata=metadata,
        )

    def _determine_source_type(
        self,
        result: SearchResult,
        query: 'DiscoveryQuery',
        source_types: List[SourceType],
        domain: Optional[str] = None,
        brand_domains: Optional[Set[str]] = None,
    ) -> SourceType:
        """Determine source type from result metadata, falling back to query intent.

        Args:
            result: The SearchResult.
            query: The originating DiscoveryQuery.
            source_types: Allowed source types for filtering.
            domain: The normalized result domain (for brand matching).
            brand_domains: Brand/manufacturer domains for OFFICIAL classification.
        """
        if brand_domains is None:
            brand_domains = set()


        # Prefer explicit category information from the search provider.
        if result.category:
            category_lower = result.category.lower()
            category_map = {
                "official": SourceType.OFFICIAL,
                "retailer": SourceType.RETAILER,
                "review": SourceType.REVIEW,
                "news": SourceType.NEWS,
                "forum": SourceType.FORUM,
                "social": SourceType.SOCIAL,
                "documentation": SourceType.DOCUMENTATION,
            }


            for key, source_type in category_map.items():
                if key in category_lower and source_type in source_types:
                    return source_type


        # An OFFICIAL query is only classified as OFFICIAL when the result
        # domain belongs to a known brand/manufacturer domain. Unrelated
        # third-party domains (e.g. Scribd) must never be auto-promoted to
        # OFFICIAL.
        if query.source_type == SourceType.OFFICIAL:
            if (
                SourceType.OFFICIAL in source_types
                and domain
                and is_brand_domain(domain, brand_domains)
            ):
                return SourceType.OFFICIAL
            if SourceType.OTHER in source_types:
                return SourceType.OTHER
            return SourceType.OTHER


        # Preserve existing query-intent behavior for other source types.
        if query.source_type in source_types:
            return query.source_type


        # Default to OTHER if allowed.
        if SourceType.OTHER in source_types:
            return SourceType.OTHER


        return source_types[0] if source_types else SourceType.OTHER

    def _has_query_overlap(self, result: SearchResult, query: 'DiscoveryQuery') -> bool:
        """Return True when the result title/description shares terms with the query.

        Deterministic token-overlap check used to gate low-ranked results and
        to boost relevance for results that mention the queried terms.

        Args:
            result: The SearchResult.
            query: The originating DiscoveryQuery.

        Returns:
            True if any meaningful query term appears in the result text.
        """
        haystack = " ".join(filter(None, [result.title, result.description])).lower()
        if not haystack:
            return False

        for term in query.query.lower().split():
            if len(term) < 3 or not term.isalnum():
                continue
            if term in haystack:
                return True

        return False



    def _calculate_relevance(
        self,
        result: SearchResult,
        query: Optional['DiscoveryQuery'] = None,
    ) -> float:
        """Calculate a relevance score for a search result.

        Position-based scoring when position is available (1.0 at rank 1,
        decreasing to 0.1 at rank 10), defaulting to 0.5 otherwise. A small
        deterministic boost is applied when the result content overlaps the
        query terms so on-topic results outrank incidental ones.

        Args:
            result: The SearchResult.
            query: The originating DiscoveryQuery (optional).

        Returns:
            Relevance score between 0.0 and 1.0.
        """
        if result.position is not None and result.position > 0:
            # Position-based scoring: higher position = higher score
            # Position 1 gets 1.0, position 10 gets 0.1
            score = max(0.1, min(1.0, 1.0 - (result.position - 1) * 0.1))
        else:
            # Default score
            score = 0.5

        if query is not None and self._has_query_overlap(result, query):
            score = min(1.0, score + _CONTENT_MATCH_BOOST)

        return score


_search_executor: Optional[SearchExecutor] = None


def get_search_executor() -> SearchExecutor:
    """Return the singleton SearchExecutor instance."""
    global _search_executor
    if _search_executor is None:
        _search_executor = SearchExecutor()
    return _search_executor