"""Source Discovery fetcher — connects URL normalization to web acquisition.

This module is a thin orchestration layer that:

1. Normalizes a raw URL
2. Calls the WebAcquisitionService.scrape_url() (Crawl4AI)
3. Converts the result to an application-level FetchedSource model

The fetcher does NOT:
- Import SearXNG/Crawl4AI clients directly
- Implement retry logic (WebAcquisitionService owns retries)
- Add Langfuse tracing (WebAcquisitionService already emits observations)
- Log sensitive data (API keys, headers)

Architecture::

    raw URL
        ↓
    normalize_source_url()
        ↓
    SourceFetcher.fetch_source()
        ↓
    WebAcquisitionService.scrape_url()  (Crawl4AI)
        ↓
    FetchedSource (application-level model)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from app.modules.source_discovery.url_normalizer import (
    InvalidSourceUrlError,
    normalize_source_url,
)
from app.services.web_acquisition.errors import (
    WebAcquisitionAuthError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)
from app.services.web_acquisition.models import ScrapeResult
from app.services.web_acquisition.service import (
    WebAcquisitionService,
    get_web_acquisition_service,
)


class FetchSourceError(Exception):
    """Base exception for fetch source errors."""


@dataclass
class FetchedSource:
    """Application-level result from fetching a source URL.

    This model is independent of web acquisition SDK internals and
    provides only the fields needed by the Source Discovery pipeline.

    Attributes:
        url: The normalized URL that was fetched.
        original_url: The original URL before normalization.
        title: Page title (if available).
        markdown: Page content in markdown format.
        html: Page content in HTML format (if available).
        domain: Domain name.
        status_code: HTTP status code (if available).
        success: Whether the fetch was successful.
        error: Error message if the fetch failed.
        metadata: Additional metadata from the source.
    """

    url: str
    original_url: str
    title: Optional[str] = None
    markdown: Optional[str] = None
    html: Optional[str] = None
    domain: Optional[str] = None
    status_code: Optional[int] = None
    success: bool = True
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    artifacts: list = field(default_factory=list)  # List of {url, title} dicts from scraper


def _convert_scrape_result(
    scrape_result: ScrapeResult,
    original_url: str,
) -> FetchedSource:
    """Convert a WebAcquisition ScrapeResult to a FetchedSource."""
    title = None
    domain = None
    status_code = None
    extra_metadata = {}

    if scrape_result.metadata:
        title = scrape_result.metadata.title
        status_code = scrape_result.metadata.status_code
        if scrape_result.metadata.extra:
            extra_metadata.update(scrape_result.metadata.extra)
        if scrape_result.metadata.source_url:
            from urllib.parse import urlparse
            try:
                parsed = urlparse(scrape_result.url)
                domain = parsed.hostname
            except Exception:
                pass

    return FetchedSource(
        url=scrape_result.url,
        original_url=original_url,
        title=title,
        markdown=scrape_result.markdown,
        html=scrape_result.html,
        domain=domain,
        status_code=status_code,
        success=scrape_result.success,
        error=scrape_result.error,
        metadata=extra_metadata,
        artifacts=getattr(scrape_result, "artifacts", []),
    )


async def fetch_source(
    url: str,
    *,
    formats: Optional[list[str]] = None,
    only_main_content: bool = True,
    timeout: Optional[int] = None,
    service: Optional[WebAcquisitionService] = None,
) -> FetchedSource:
    """Fetch a source URL through the web acquisition service.

    This is a thin orchestration layer that:
    1. Normalizes the URL (rejects invalid URLs)
    2. Calls WebAcquisitionService.scrape_url()
    3. Converts the result to FetchedSource

    The fetcher does NOT implement retries or add Langfuse tracing.
    WebAcquisitionService owns retry behavior and emits Langfuse observations.

    Args:
        url: The raw URL to fetch.
        formats: Output formats to request (default: ["markdown"]).
        only_main_content: Extract only main content, skip navigation.
        timeout: Request timeout in seconds.
        service: Optional WebAcquisitionService instance (for testing).

    Returns:
        FetchedSource with the fetched content.

    Raises:
        InvalidSourceUrlError: If the URL is invalid.
        WebAcquisitionAuthError: If authentication fails.
        WebAcquisitionRateLimitError: If rate limit is exceeded.
        WebAcquisitionTimeoutError: If request times out.
        WebAcquisitionNetworkError: If network error occurs.
    """
    # Step 1: Normalize URL (rejects invalid URLs before calling the service)
    normalized_url = normalize_source_url(url)

    # Step 2: Get WebAcquisitionService
    if service is None:
        service = get_web_acquisition_service()

    # Step 3: Call WebAcquisitionService.scrape_url()
    # Errors are NOT swallowed — WebAcquisitionAuthError, etc. propagate to caller
    scrape_result = await service.scrape_url(
        normalized_url,
        formats=formats,
        only_main_content=only_main_content,
        timeout=timeout,
    )

    # Step 4: Convert to FetchedSource
    return _convert_scrape_result(scrape_result, original_url=url)
