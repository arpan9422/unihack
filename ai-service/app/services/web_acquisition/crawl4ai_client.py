"""Async Crawl4AI client for webpage extraction and crawling.

Communicates with a self-hosted Crawl4AI server over HTTP. The browser
runtime (Chromium/Playwright) lives inside the Crawl4AI service container —
this AI service never installs browser dependencies.

Configuration comes from environment variables:

- ``CRAWL4AI_URL`` — base URL of the Crawl4AI server (e.g. ``http://localhost:11235``).
- ``CRAWL4AI_TIMEOUT`` — request timeout in seconds.

Crawl4AI server API (Docker image ``unclecode/crawl4ai``, pinned 0.8.x):

- ``POST /crawl`` — submit a crawl job with ``{"urls": [...], "priority": 10}``.
  Returns ``{"results": [...]}`` inline (sync). Older API revisions could
  return ``{"task_id": "..."}`` for async jobs, polled via ``GET /task/{task_id}``;
  the client supports both so it works across Crawl4AI server revisions.

Performance strategy: lightweight extraction is the default. Browser/JSPages are only rendered when the caller explicitly requests dynamic
interaction (``render_js=True``) — the client does NOT browser-render
every page.
"""
from __future__ import annotations

import asyncio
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
from app.services.web_acquisition.models import (
    CrawlResult,
    DiscoveredLink,
    ScrapeMetadata,
    ScrapeResult,
)

logger = logging.getLogger(__name__)

# Crawl4AI returns an explicit error status when the job fails.
_TASK_COMPLETED = "completed"
_TASK_FAILED = "failed"
_TASK_PENDING = "pending"

# Default poll interval for async crawl jobs.
_POLL_INTERVAL_S = 0.5


class Crawl4AIClient:
    """Async HTTP client for a self-hosted Crawl4AI server."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        """Initialize the client.

        Args:
            base_url: Crawl4AI base URL. Defaults to ``CRAWL4AI_URL`` setting.
            timeout: Request timeout in seconds. Defaults to ``CRAWL4AI_TIMEOUT``.
            client: Optional pre-configured httpx client (for testing).
        """
        settings = get_settings()
        self._base_url = (base_url or settings.crawl4ai_url).rstrip("/")
        self._timeout = timeout if timeout is not None else settings.crawl4ai_timeout
        if not self._base_url:
            raise WebAcquisitionConfigurationError(
                "CRAWL4AI_URL is not configured. Set CRAWL4AI_URL to the "
                "Crawl4AI server base URL (e.g. http://localhost:11235)."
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

    # ------------------------------------------------------------------
    # Scrape (single page extraction)
    # ------------------------------------------------------------------

    async def scrape_url(
        self,
        url: str,
        *,
        formats: Optional[List[str]] = None,
        only_main_content: bool = True,
        render_js: bool = False,
        timeout: Optional[float] = None,
    ) -> ScrapeResult:
        """Extract a single webpage via Crawl4AI.

        Args:
            url: The URL to extract.
            formats: Requested content formats (e.g. ["markdown", "html"]).
            only_main_content: Whether to skip navigation/boilerplate.
            render_js: Force JavaScript/browser rendering (dynamic pages).
            timeout: Optional per-request timeout override.

        Returns:
            Normalized ScrapeResult.

        Raises:
            WebAcquisitionConfigurationError: CRAWL4AI_URL not configured.
            WebAcquisitionAuthError: Crawl4AI returned 401/403.
            WebAcquisitionRateLimitError: Crawl4AI returned 429.
            WebAcquisitionTimeoutError: Request timed out.
            WebAcquisitionNetworkError: Connection/network failure.
            WebAcquisitionAPIError: HTTP error or malformed response.
        """
        pages = await self._submit_and_wait(
            [url],
            only_main_content=only_main_content,
            render_js=render_js,
            formats=formats,
            timeout=timeout,
        )

        if not pages:
            return ScrapeResult(url=url, success=False, error="Crawl4AI returned no pages")

        page = pages[0]
        return self._normalize_scrape(url, page)

    # ------------------------------------------------------------------
    # Link discovery
    # ------------------------------------------------------------------

    async def discover_links(
        self,
        url: str,
        *,
        render_js: bool = False,
        timeout: Optional[float] = None,
    ) -> List[DiscoveredLink]:
        """Extract a page and return the links discovered on it.

        Args:
            url: The URL to extract.
            render_js: Force JavaScript rendering for dynamic pages.
            timeout: Optional per-request timeout override.

        Returns:
            List of DiscoveredLink objects (may be empty).
        """
        try:
            pages = await self._submit_and_wait(
                [url],
                only_main_content=True,
                render_js=render_js,
                formats=["html"],
                timeout=timeout,
            )
        except Exception:
            raise

        if not pages:
            return []

        page = pages[0]
        raw_links = (
            (page.get("links") or {})
            if isinstance(page.get("links"), dict)
            else {}
        )

        links: List[DiscoveredLink] = []
        seen: set = set()
        # Crawl4AI exposes links as {"internal": [...], "external": [...]}.
        for bucket in ("internal", "external"):
            for href in raw_links.get(bucket) or []:
                link_url = href.get("href") if isinstance(href, dict) else href
                if not link_url or not str(link_url).startswith(("http://", "https://")):
                    continue
                if link_url in seen:
                    continue
                seen.add(link_url)
                links.append(
                    DiscoveredLink(
                        url=link_url,
                        title=href.get("text") if isinstance(href, dict) else None,
                        metadata={"bucket": bucket, "source_page": url},
                    )
                )
        return links

    # ------------------------------------------------------------------
    # Crawl (explicit, bounded)
    # ------------------------------------------------------------------

    async def crawl_url(
        self,
        url: str,
        *,
        limit: int = 10,
        only_main_content: bool = True,
        render_js: bool = False,
        formats: Optional[List[str]] = None,
        timeout: Optional[float] = None,
    ) -> CrawlResult:
        """Crawl a website starting at ``url`` with a bounded page limit.

        The crawl is explicitly requested by the caller — the default
        extraction path does NOT crawl. ``limit`` is always clamped to a
        sane upper bound to avoid unbounded crawling.

        Args:
            url: The URL to start crawling from.
            limit: Maximum number of pages to crawl (clamped to [1, 50]).
            only_main_content: Skip navigation/boilerplate.
            render_js: Force JavaScript rendering.
            formats: Requested content formats.
            timeout: Optional per-request timeout override.

        Returns:
            Normalized CrawlResult.
        """
        bounded_limit = max(1, min(int(limit), 50))
        pages = await self._submit_and_wait(
            [url],
            only_main_content=only_main_content,
            render_js=render_js,
            formats=formats,
            timeout=timeout,
            max_pages=bounded_limit,
        )

        results = [
            self._normalize_scrape(page.get("url") or url, page) for page in pages
        ]
        return CrawlResult(
            status=_TASK_COMPLETED if pages else _TASK_FAILED,
            pages=len(results),
            total=bounded_limit,
            results=results,
            error=None if pages else "Crawl4AI returned no pages",
        )

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    async def _submit_and_wait(
        self,
        urls: List[str],
        *,
        only_main_content: bool,
        render_js: bool,
        formats: Optional[List[str]],
        timeout: Optional[float],
        max_pages: int = 1,
    ) -> List[dict]:
        """Submit a crawl job and poll until completion.

        Returns the list of raw page dicts on success.
        """
        client = await self._get_client()
        payload: dict = {"urls": urls, "priority": 10}

        if max_pages > 1:
            payload["max_pages"] = max_pages
            payload["deep_crawl"] = True

        crawler_config_params: dict = {"cache_mode": "bypass"}
        if only_main_content:
            crawler_config_params["exclude_external_links"] = True
        if render_js:
            # Browser rendering is only enabled when explicitly requested.
            crawler_config_params["magic"] = True
            crawler_config_params["simulate_user"] = True

        # A lightweight HTTP fetch is the default; browser rendering is only
        # forced for dynamic pages via ``magic``.
        if crawler_config_params:
            payload["crawler_config"] = {
                "type": "CrawlerRunConfig",
                "params": crawler_config_params,
            }

        effective_timeout = min(timeout if timeout is not None else self._timeout, 8.0)
        try:
            response = await client.post(
                f"{self._base_url}/crawl",
                json=payload,
                timeout=effective_timeout,
            )
        except httpx.TimeoutException as exc:
            raise WebAcquisitionTimeoutError(
                f"Crawl4AI request timed out for '{urls}': {exc}"
            ) from exc
        except httpx.TransportError as exc:
            raise WebAcquisitionNetworkError(
                f"Crawl4AI connection failed for '{urls}': {exc}"
            ) from exc

        if response.status_code == 401 or response.status_code == 403:
            raise WebAcquisitionAuthError(
                f"Crawl4AI returned HTTP {response.status_code} "
                "(authentication/authorization failed)"
            )
        if response.status_code == 429:
            raise WebAcquisitionRateLimitError("Crawl4AI rate limit exceeded")
        if response.status_code >= 400:
            raise WebAcquisitionAPIError(
                f"Crawl4AI returned HTTP {response.status_code}: {response.text[:500]}"
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise WebAcquisitionAPIError(
                "Crawl4AI returned a malformed (non-JSON) response"
            ) from exc

        # Sync response: results are returned inline.
        if data.get("results"):
            return data["results"]

        # Async response: poll /task/{task_id} until completion.
        task_id = data.get("task_id")
        if not task_id:
            raise WebAcquisitionAPIError(
                "Crawl4AI response contained neither results nor a task_id"
            )

        return await self._poll_task(client, task_id, timeout=timeout)

    async def _poll_task(
        self,
        client: httpx.AsyncClient,
        task_id: str,
        *,
        timeout: Optional[float],
    ) -> List[dict]:
        """Poll a Crawl4AI task until completed or failed.

        Each poll request carries its own bounded timeout so a hung
        server response cannot stall the caller past the overall
        deadline: the per-request timeout is clamped to the remaining
        time (or the client timeout, whichever is smaller).
        """
        deadline = None
        if timeout is not None:
            deadline = asyncio.get_event_loop().time() + timeout

        while True:
            now = asyncio.get_event_loop().time()
            if deadline is not None and now > deadline:
                raise WebAcquisitionTimeoutError(
                    f"Crawl4AI task {task_id} did not complete within timeout"
                )

            # Bound each poll request so a single hung response cannot
            # exceed the overall wall-clock deadline.
            remaining = None
            if deadline is not None:
                remaining = max(0.0, deadline - asyncio.get_event_loop().time())
            poll_timeout = min(
                remaining if remaining is not None else self._timeout,
                self._timeout,
            )

            try:
                status_response = await client.get(
                    f"{self._base_url}/task/{task_id}",
                    timeout=poll_timeout,
                )
            except httpx.TimeoutException as exc:
                raise WebAcquisitionTimeoutError(
                    f"Crawl4AI task poll timed out for task {task_id}: {exc}"
                ) from exc
            except httpx.TransportError as exc:
                raise WebAcquisitionNetworkError(
                    f"Crawl4AI task poll connection failed for task {task_id}: {exc}"
                ) from exc

            if status_response.status_code == 429:
                raise WebAcquisitionRateLimitError(
                    f"Crawl4AI rate limit exceeded while polling task {task_id}"
                )
            if status_response.status_code >= 400:
                raise WebAcquisitionAPIError(
                    f"Crawl4AI task poll returned HTTP {status_response.status_code} "
                    f"for task {task_id}"
                )

            try:
                status = status_response.json()
            except ValueError as exc:
                raise WebAcquisitionAPIError(
                    f"Crawl4AI task poll returned malformed JSON for task {task_id}"
                ) from exc

            state = status.get("status")
            if state == _TASK_COMPLETED:
                result = status.get("result") or {}
                pages = result.get("results") or []
                if isinstance(pages, dict):
                    pages = pages.get("results") or []
                return pages
            if state == _TASK_FAILED:
                raise WebAcquisitionAPIError(
                    f"Crawl4AI task {task_id} failed: "
                    f"{status.get('error') or status.get('result') or 'unknown error'}"
                )

            await asyncio.sleep(_POLL_INTERVAL_S)

    @staticmethod
    def _normalize_scrape(url: str, page: dict) -> ScrapeResult:
        """Convert a Crawl4AI page dict to a normalized ScrapeResult."""
        metadata_raw = page.get("metadata") or {}
        success = bool(page.get("success", True))

        metadata = ScrapeMetadata(
            title=metadata_raw.get("title") if isinstance(metadata_raw, dict) else None,
            description=(
                metadata_raw.get("description") if isinstance(metadata_raw, dict) else None
            ),
            language=(
                metadata_raw.get("language") if isinstance(metadata_raw, dict) else None
            ),
            source_url=url,
            final_url=(
                metadata_raw.get("final_url") if isinstance(metadata_raw, dict) else None
            ),
            status_code=(
                metadata_raw.get("status_code") if isinstance(metadata_raw, dict) else None
            ),
            extra=metadata_raw if isinstance(metadata_raw, dict) else {},
        )

        error = None
        if not success:
            error = page.get("error_message") or page.get("error") or "Unknown error"

        markdown_raw = page.get("markdown")
        if isinstance(markdown_raw, dict):
            markdown = (
                markdown_raw.get("raw_markdown")
                or markdown_raw.get("fit_markdown")
                or ""
            )
        elif isinstance(markdown_raw, str):
            markdown = markdown_raw
        else:
            markdown = ""

        return ScrapeResult(
            url=url,
            markdown=markdown,
            html=page.get("html"),
            metadata=metadata,
            success=success,
            error=error,
        )


_crawl4ai_client: Optional[Crawl4AIClient] = None


def get_crawl4ai_client() -> Crawl4AIClient:
    """Return the singleton Crawl4AIClient instance."""
    global _crawl4ai_client
    if _crawl4ai_client is None:
        _crawl4ai_client = Crawl4AIClient()
    return _crawl4ai_client


def shutdown_crawl4ai_client() -> None:
    """Reset the singleton Crawl4AI client (used in tests/shutdown)."""
    global _crawl4ai_client
    _crawl4ai_client = None