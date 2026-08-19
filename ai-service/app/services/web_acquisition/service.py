"""Web Acquisition service — provider-independent boundary.

All web search/scrape/crawl operations MUST go through this module.
LangGraph nodes and pipeline modules depend only on
:class:`WebAcquisitionService`; they never import Jina, SearXNG, or
Crawl4AI clients directly.

Architecture::

    LangGraph nodes / pipeline modules
        ↓
    WebAcquisitionService (this module)
        ↓
    SearchProvider (jina | searxng)  |  Crawl4AIClient (scrape/crawl/links)
        ↓
    Jina Search API | SearXNG server  |  Crawl4AI server (Chromium/Playwright)

Observability: each operation emits a Langfuse span observation via the
existing observability infrastructure (same pattern as the retired
Firecrawl service).

The concrete implementation is ``WebAcquisitionClient``, composed of a
pluggable :class:`SearchProvider` (Jina by default, SearXNG optional) and
a Crawl4AI client (scrape/crawl/link discovery). Use
``get_web_acquisition_service()`` for the singleton.
"""
from __future__ import annotations

import abc
import logging
import time
from typing import List, Optional
from urllib.parse import urlparse

from app.core.config import get_settings
from app.services.web_acquisition.crawl4ai_client import (
    Crawl4AIClient,
    get_crawl4ai_client,
)
from app.services.web_acquisition.errors import (
    WebAcquisitionAuthError,
    WebAcquisitionConfigurationError,
)
from app.services.web_acquisition.models import (
    CrawlResult,
    DiscoveredLink,
    ScrapeResult,
    SearchData,
)
from app.services.web_acquisition.search_providers import (
    SearchProvider,
    SearXNGSearchProvider,
    get_search_provider,
)
from app.services.web_acquisition.searxng_client import SearXNGClient

logger = logging.getLogger(__name__)


def _get_langfuse_client():
    """Lazy import to avoid circular dependencies."""
    from app.services.observability.langfuse_client import get_langfuse_client
    return get_langfuse_client()


def _extract_domain(url: str) -> str:
    """Extract domain from URL for logging (no sensitive data)."""
    try:
        parsed = urlparse(url)
        return parsed.netloc or url
    except Exception:
        return "unknown"


class WebAcquisitionService(abc.ABC):
    """Provider-independent web acquisition interface.

    Concrete implementations combine a pluggable search provider (Jina or
    SearXNG) and scrape + crawl + link discovery (Crawl4AI) behind this
    stable contract.
    """

    @abc.abstractmethod
    async def search(
        self,
        query: str,
        *,
        source_types: Optional[List[str]] = None,
        limit: int = 10,
        timeout: Optional[int] = None,
        engines: Optional[List[str]] = None,
    ) -> Optional[SearchData]:
        """Search for web content.

        Args:
            query: The search query text.
            source_types: Source types to search (default: ["web"]).
            limit: Maximum number of results.
            timeout: Request timeout in seconds.
            engines: Optional engine names to restrict the search to.

        Returns:
            SearchData with results, or None when not configured.
        """

    @abc.abstractmethod
    async def scrape_url(
        self,
        url: str,
        *,
        formats: Optional[List[str]] = None,
        only_main_content: bool = True,
        render_js: bool = False,
        timeout: Optional[int] = None,
    ) -> ScrapeResult:
        """Extract a single webpage.

        Args:
            url: The URL to extract.
            formats: Output formats to request (default: ["markdown"]).
            only_main_content: Extract only main content, skip navigation.
            render_js: Force browser/JS rendering (dynamic pages).
            timeout: Request timeout in seconds.

        Returns:
            Normalized ScrapeResult.
        """

    @abc.abstractmethod
    async def crawl_url(
        self,
        url: str,
        *,
        limit: int = 10,
        formats: Optional[List[str]] = None,
        only_main_content: bool = True,
        timeout: Optional[int] = None,
    ) -> CrawlResult:
        """Explicitly crawl a website starting at ``url`` (bounded)."""

    @abc.abstractmethod
    async def discover_links(
        self,
        url: str,
        *,
        render_js: bool = False,
        timeout: Optional[int] = None,
    ) -> List[DiscoveredLink]:
        """Extract a page and return the links discovered on it."""


class WebAcquisitionClient(WebAcquisitionService):
    """Concrete web acquisition service composed of a SearchProvider + Crawl4AI."""

    def __init__(
        self,
        search_provider: Optional[SearchProvider] = None,
        searxng_client: Optional[SearXNGClient] = None,
        crawl4ai_client: Optional[Crawl4AIClient] = None,
    ) -> None:
        """Initialize the client.

        Args:
            search_provider: Optional SearchProvider (for testing). Defaults
                to the provider selected by ``SEARCH_PROVIDER``.
            searxng_client: Optional SearXNG client (legacy, for testing).
                Only used when ``search_provider`` is not provided.
            crawl4ai_client: Optional Crawl4AI client (for testing).
        """
        self._search_provider = search_provider
        self._searxng = searxng_client
        self._crawl4ai = crawl4ai_client

    def _get_search_provider(self) -> SearchProvider:
        if self._search_provider is not None:
            return self._search_provider
        if self._searxng is not None:
            # Backward compatibility: a raw SearXNG client is wrapped in a
            # SearXNG search provider.
            return SearXNGSearchProvider(client=self._searxng)
        return get_search_provider()

    def _get_crawl4ai(self) -> Crawl4AIClient:
        if self._crawl4ai is None:
            self._crawl4ai = get_crawl4ai_client()
        return self._crawl4ai

    # ------------------------------------------------------------------
    # Search (SearchProvider)
    # ------------------------------------------------------------------

    async def search(
        self,
        query: str,
        *,
        source_types: Optional[List[str]] = None,
        limit: int = 10,
        timeout: Optional[int] = None,
        engines: Optional[List[str]] = None,
    ) -> Optional[SearchData]:
        """Search using the configured SearchProvider (Jina by default).

        Args:
            query: The search query text.
            source_types: Source types to search (default: ["web"]).
            limit: Maximum number of results.
            timeout: Request timeout in seconds.
            engines: Optional engine names to restrict the search to
                (e.g. ``["bing"]``). This is a SearXNG-specific concern;
                providers that do not support engine selection ignore it.

        Returns:
            SearchData with web results, or None when the search provider is
            not configured.
        """
        if source_types is None:
            source_types = ["web"]
        if engines is None:
            engines = ["bing"]

        start = time.monotonic()
        lf_span = None
        lf_client = _get_langfuse_client()
        if lf_client is not None:
            try:
                lf_span = lf_client.start_observation(
                    name="web_acquisition.search",
                    as_type="tool",
                    input={"query": query, "source_types": source_types},
                    metadata={"operation": "search", "query": query, "limit": limit},
                )
            except Exception:
                lf_span = None

        try:
            results = await self._get_search_provider().search(
                query,
                max_results=limit,
                timeout=timeout,
                engines=engines,
            )
            duration = time.monotonic() - start

            if lf_span is not None:
                try:
                    lf_span.update(
                        output={
                            "success": True,
                            "duration_seconds": round(duration, 3),
                            "result_count": len(results),
                        },
                    )
                except Exception:
                    pass

            logger.debug("Search '%s' completed in %.2fs", query, duration)
            return SearchData(web=results)

        except Exception as exc:
            duration = time.monotonic() - start
            error_msg = str(exc)
            error_type = type(exc).__name__
            if lf_span is not None:
                try:
                    lf_span.update(
                        level="ERROR",
                        status_message=f"{error_type}: {error_msg}",
                        output={
                            "success": False,
                            "duration_seconds": round(duration, 3),
                            "error_type": error_type,
                        },
                    )
                except Exception:
                    pass
            raise

    # ------------------------------------------------------------------
    # Scrape (Crawl4AI)
    # ------------------------------------------------------------------

    async def scrape_url(
        self,
        url: str,
        *,
        formats: Optional[List[str]] = None,
        only_main_content: bool = True,
        render_js: bool = False,
        timeout: Optional[int] = None,
    ) -> ScrapeResult:
        """Extract a webpage using Crawl4AI.

        Args:
            url: The URL to extract.
            formats: Output formats to request (default: ["markdown"]).
            only_main_content: Extract only main content, skip navigation.
            render_js: Force browser/JS rendering for dynamic pages.
            timeout: Request timeout in seconds.

        Returns:
            Normalized ScrapeResult.
        """
        domain = _extract_domain(url)
        start = time.monotonic()

        lf_span = None
        lf_client = _get_langfuse_client()
        if lf_client is not None:
            try:
                lf_span = lf_client.start_observation(
                    name="web_acquisition.scrape",
                    as_type="tool",
                    input={"url": url, "domain": domain, "formats": formats},
                    metadata={
                        "operation": "scrape",
                        "domain": domain,
                        "only_main_content": only_main_content,
                        "render_js": render_js,
                    },
                )
            except Exception:
                lf_span = None

        result: Optional[ScrapeResult] = None
        crawl4ai_exc: Optional[Exception] = None

        # 1. Primary: Crawl4AI (bounded timeout 6s)
        crawl_timeout = min(timeout or 6.0, 6.0)
        try:
            result = await self._get_crawl4ai().scrape_url(
                url,
                formats=formats,
                only_main_content=only_main_content,
                render_js=render_js,
                timeout=crawl_timeout,
            )
        except Exception as exc:
            crawl4ai_exc = exc
            logger.debug("Crawl4AI scrape failed for %s: %s", url, exc)
            if isinstance(exc, (WebAcquisitionAuthError, WebAcquisitionConfigurationError)):
                if lf_span is not None:
                    try:
                        duration = time.monotonic() - start
                        lf_span.update(
                            level="ERROR",
                            status_message=f"{type(exc).__name__}: {exc}",
                            output={
                                "success": False,
                                "duration_seconds": round(duration, 3),
                                "error_type": type(exc).__name__,
                            },
                        )
                    except Exception:
                        pass
                raise

        def _is_unusable(res: Optional[ScrapeResult]) -> bool:
            if res is None or not res.success:
                return True
            md_len = len(res.markdown.strip()) if res.markdown else 0
            html_len = len(res.html.strip()) if res.html else 0
            if md_len < 50 and html_len < 100:
                return True
            err_text = (res.error or "").lower()
            if any(k in err_text for k in ["403", "401", "500", "cloudflare", "bot", "captcha", "access denied", "forbidden", "protocol_error", "net::err", "timed out", "timeout"]):
                return True
            if res.metadata and res.metadata.status_code in (401, 403, 429, 500, 502, 503):
                return True
            return False

        # 2. Fallback: Jina Reader (bypasses Cloudflare/anti-bot, bounded timeout 5s)
        if _is_unusable(result):
            try:
                from app.services.web_acquisition.jina_client import get_jina_client
                jina = get_jina_client()
                jina_result = await jina.scrape_url(url, timeout=min(timeout or 5.0, 5.0))
                if not _is_unusable(jina_result):
                    logger.info("Anti-bot bypass succeeded with Jina Reader for %s", url)
                    result = jina_result
                    crawl4ai_exc = None
            except Exception as jina_err:
                logger.debug("Jina Reader fallback failed for %s: %s", url, jina_err)

        # 3. Fallback: Direct HTTPX (bounded timeout 5s)
        if _is_unusable(result):
            try:
                import httpx
                headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                }
                async with httpx.AsyncClient(timeout=min(timeout or 5.0, 5.0), follow_redirects=True) as http_client:
                    resp = await http_client.get(url, headers=headers)
                    if resp.status_code < 400 and resp.text and len(resp.text.strip()) > 100:
                        logger.info("Direct HTTPX fallback succeeded for %s", url)
                        from app.services.web_acquisition.models import ScrapeMetadata
                        result = ScrapeResult(
                            url=url,
                            html=resp.text,
                            markdown=resp.text[:50000],
                            success=True,
                            metadata=ScrapeMetadata(
                                status_code=resp.status_code,
                                source_url=url,
                                extra={"acquisition_method": "direct_httpx"},
                            ),
                        )
                        crawl4ai_exc = None
            except Exception as http_err:
                logger.debug("Direct HTTPX fallback failed for %s: %s", url, http_err)

        duration = time.monotonic() - start

        # If still failed with an exception and no result
        if result is None and crawl4ai_exc is not None:
            error_msg = str(crawl4ai_exc)
            error_type = type(crawl4ai_exc).__name__
            if lf_span is not None:
                try:
                    lf_span.update(
                        level="ERROR",
                        status_message=f"{error_type}: {error_msg}",
                        output={
                            "success": False,
                            "duration_seconds": round(duration, 3),
                            "error_type": error_type,
                        },
                    )
                except Exception:
                    pass
            raise crawl4ai_exc

        if result is None:
            result = ScrapeResult(url=url, success=False, error="All scrape methods failed")

        if lf_span is not None:
            try:
                content_len = len(result.markdown) if result.markdown else (len(result.html) if result.html else 0)
                lf_span.update(
                    output={
                        "success": result.success,
                        "duration_seconds": round(duration, 3),
                        "content_length": content_len,
                        "status_code": (
                            result.metadata.status_code if result.metadata else None
                        ),
                    },
                )
            except Exception:
                pass

        logger.debug("Scraped %s in %.2fs (success=%s)", url, duration, result.success)
        return result

    # ------------------------------------------------------------------
    # Crawl (Crawl4AI, explicitly requested)
    # ------------------------------------------------------------------

    async def crawl_url(
        self,
        url: str,
        *,
        limit: int = 10,
        formats: Optional[List[str]] = None,
        only_main_content: bool = True,
        timeout: Optional[int] = None,
    ) -> CrawlResult:
        """Crawl a website using Crawl4AI (explicitly requested, bounded)."""
        domain = _extract_domain(url)
        start = time.monotonic()

        lf_span = None
        lf_client = _get_langfuse_client()
        if lf_client is not None:
            try:
                lf_span = lf_client.start_observation(
                    name="web_acquisition.crawl",
                    as_type="tool",
                    input={"url": url, "domain": domain, "limit": limit},
                    metadata={"operation": "crawl", "domain": domain, "limit": limit},
                )
            except Exception:
                lf_span = None

        try:
            result = await self._get_crawl4ai().crawl_url(
                url,
                limit=limit,
                formats=formats,
                only_main_content=only_main_content,
                timeout=timeout,
            )
            duration = time.monotonic() - start

            if lf_span is not None:
                try:
                    lf_span.update(
                        output={
                            "success": result.status == "completed",
                            "duration_seconds": round(duration, 3),
                            "pages_completed": result.pages,
                            "total_pages": result.total,
                        },
                    )
                except Exception:
                    pass

            logger.debug("Crawled %s in %.2fs: %d pages", url, duration, len(result.results))
            return result

        except Exception as exc:
            duration = time.monotonic() - start
            error_msg = str(exc)
            error_type = type(exc).__name__
            if lf_span is not None:
                try:
                    lf_span.update(
                        level="ERROR",
                        status_message=f"{error_type}: {error_msg}",
                        output={
                            "success": False,
                            "duration_seconds": round(duration, 3),
                            "error_type": error_type,
                        },
                    )
                except Exception:
                    pass
            raise

    # ------------------------------------------------------------------
    # Link discovery (Crawl4AI)
    # ------------------------------------------------------------------

    async def discover_links(
        self,
        url: str,
        *,
        render_js: bool = False,
        timeout: Optional[int] = None,
    ) -> List[DiscoveredLink]:
        """Extract a page and return discovered links (Crawl4AI)."""
        return await self._get_crawl4ai().discover_links(
            url,
            render_js=render_js,
            timeout=timeout,
        )


_service: Optional[WebAcquisitionClient] = None


def get_web_acquisition_service() -> WebAcquisitionService:
    """Return the singleton WebAcquisitionService instance."""
    global _service
    if _service is None:
        _service = WebAcquisitionClient()
    return _service


def shutdown_web_acquisition() -> None:
    """Reset the singleton web acquisition service (used in tests/shutdown)."""
    global _service
    _service = None