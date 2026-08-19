"""Web Interaction service — connects SelectedSource to web acquisition.

This module is the application-level service for the Web Interaction
pipeline stage. It interacts with selected sources, discovers relevant
links and technical documents, and returns typed, checkpoint-safe results.

Architecture::

    SelectedSource
        ↓
    interact_with_source()
        ↓
    WebAcquisitionService.scrape_url()  (Crawl4AI)
        ↓
    WebInteractionResult (application-level, checkpoint-safe)

This module does NOT:
- Import SearXNG/Crawl4AI clients directly (uses WebAcquisitionService)
- Implement retry logic (WebAcquisitionService owns retries)
- Add Langfuse observations (WebAcquisitionService already emits them)
- Normalize URLs (source_discovery.fetcher already does this)
- Extract product attributes (extraction remains a separate stage)
- Duplicate Evidence Acquisition logic
"""
from __future__ import annotations

import asyncio
import logging
from typing import List, Optional
from urllib.parse import urljoin, urlparse

from app.modules.evidence_acquisition.models import SelectedSource
from app.modules.web_interaction.models import (
    DiscoveredLink,
    DocumentType,
    WebInteractionBatchResult,
    WebInteractionResult,
    WebInteractionStatus,
)
from app.services.web_acquisition.errors import (
    WebAcquisitionAuthError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)
from app.services.web_acquisition.service import (
    WebAcquisitionService,
    get_web_acquisition_service,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_MAX_CONCURRENCY = 3
ABSOLUTE_MAX_CONCURRENCY = 10

# Document file extensions for classification
DOCUMENT_EXTENSIONS = {
    ".pdf": DocumentType.PDF,
    ".doc": DocumentType.TECHNICAL_DOC,
    ".docx": DocumentType.TECHNICAL_DOC,
    ".xls": DocumentType.DATASHEET,
    ".xlsx": DocumentType.DATASHEET,
    ".csv": DocumentType.DATASHEET,
    ".txt": DocumentType.TECHNICAL_DOC,
    ".rtf": DocumentType.TECHNICAL_DOC,
    ".odt": DocumentType.TECHNICAL_DOC,
    ".ppt": DocumentType.TECHNICAL_DOC,
    ".pptx": DocumentType.TECHNICAL_DOC,
}

# Keywords indicating technical/manufacturer documents
TECHNICAL_KEYWORDS = frozenset({
    "manual",
    "datasheet",
    "specification",
    "specs",
    "technical",
    "documentation",
    "guide",
    "instruction",
    "brochure",
    "catalog",
    "whitepaper",
    "white-paper",
    "download",
    "pdf",
})

# Non-relevant link patterns (navigation, social, etc.)
SKIP_LINK_PATTERNS = frozenset({
    "javascript:",
    "mailto:",
    "tel:",
    "#",
    "facebook.com",
    "twitter.com",
    "linkedin.com",
    "instagram.com",
    "youtube.com",
})


# ---------------------------------------------------------------------------
# URL utilities
# ---------------------------------------------------------------------------

def _classify_document_type(url: str, title: Optional[str] = None) -> DocumentType:
    """Classify a URL as a document type based on extension and title.

    Args:
        url: The URL to classify.
        title: Optional link title for keyword-based classification.

    Returns:
        DocumentType classification.
    """
    parsed = urlparse(url)
    path_lower = parsed.path.lower()

    # Check file extension
    for ext, doc_type in DOCUMENT_EXTENSIONS.items():
        if path_lower.endswith(ext):
            return doc_type

    # Check title/URL for technical keywords
    check_text = f"{path_lower} {(title or '').lower()}"
    for keyword in TECHNICAL_KEYWORDS:
        if keyword in check_text:
            return DocumentType.TECHNICAL_DOC

    return DocumentType.UNKNOWN


def _is_relevant_link(url: str, domain: Optional[str] = None) -> bool:
    """Determine if a discovered link is relevant for product intelligence.

    Args:
        url: The URL to evaluate.
        domain: The original page's domain for same-domain checks.

    Returns:
        True if the link appears relevant.
    """
    url_lower = url.lower()

    # Skip non-HTTP links
    if not url_lower.startswith(("http://", "https://")):
        return False

    # Skip known non-relevant patterns
    for pattern in SKIP_LINK_PATTERNS:
        if pattern in url_lower:
            return False

    # Check for document extensions (always relevant)
    parsed = urlparse(url)
    path_lower = parsed.path.lower()
    for ext in DOCUMENT_EXTENSIONS:
        if path_lower.endswith(ext):
            return True

    # Check for technical keywords in URL
    for keyword in TECHNICAL_KEYWORDS:
        if keyword in path_lower:
            return True

    # Same-domain links are generally relevant
    if domain:
        link_domain = urlparse(url).hostname
        if link_domain and link_domain.lower() == domain.lower():
            return True

    return False


def _normalize_discovered_url(url: str, base_url: str) -> str:
    """Normalize a discovered URL relative to the base page URL.

    Handles relative URLs, protocol-relative URLs, and absolute URLs.

    Args:
        url: The raw discovered URL.
        base_url: The base page URL for resolving relative URLs.

    Returns:
        Normalized absolute URL.
    """
    url = url.strip()

    # Protocol-relative URLs
    if url.startswith("//"):
        base_parsed = urlparse(base_url)
        return f"{base_parsed.scheme}:{url}"

    # Relative URLs
    if not url.startswith(("http://", "https://")):
        return urljoin(base_url, url)

    return url


def _extract_links_from_markdown(
    markdown: str,
    base_url: str,
    domain: Optional[str] = None,
) -> List[DiscoveredLink]:
    """Extract and classify links from markdown content.

    Parses markdown to find URLs (both inline links and reference links),
    normalizes them, and classifies their relevance.

    Args:
        markdown: Page content in markdown format.
        base_url: The base page URL for resolving relative URLs.
        domain: The original page's domain.

    Returns:
        List of DiscoveredLink objects (deduplicated, relevance-classified).
    """
    import re

    if not markdown:
        return []

    seen_urls: set = set()
    links: List[DiscoveredLink] = []

    # Markdown link pattern: [text](url)
    link_pattern = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")

    for match in link_pattern.finditer(markdown):
        link_text = match.group(1).strip()
        raw_url = match.group(2).strip()

        # Skip anchors and empty URLs
        if not raw_url or raw_url.startswith("#"):
            continue

        # Normalize URL
        normalized = _normalize_discovered_url(raw_url, base_url)

        # Deduplicate
        if normalized in seen_urls:
            continue
        seen_urls.add(normalized)

        # Classify document type
        doc_type = _classify_document_type(normalized, link_text)

        # Determine relevance
        relevant = _is_relevant_link(normalized, domain)

        links.append(DiscoveredLink(
            url=normalized,
            title=link_text if link_text else None,
            document_type=doc_type,
            is_relevant=relevant,
            metadata={
                "raw_url": raw_url,
                "source_page": base_url,
            },
        ))

    return links


def _extract_links_from_html(
    html: str,
    base_url: str,
    domain: Optional[str] = None,
) -> List[DiscoveredLink]:
    """Extract and classify links from HTML content.

    Parses HTML to find anchor hrefs, normalizes them, and classifies
    their relevance.

    Args:
        html: Page content in HTML format.
        base_url: The base page URL for resolving relative URLs.
        domain: The original page's domain.

    Returns:
        List of DiscoveredLink objects (deduplicated, relevance-classified).
    """
    import re

    if not html:
        return []

    seen_urls: set = set()
    links: List[DiscoveredLink] = []

    # HTML anchor pattern: <a href="url" ...>text</a>
    anchor_pattern = re.compile(
        r'<a\s+[^>]*href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )

    for match in anchor_pattern.finditer(html):
        raw_url = match.group(1).strip()
        link_text = re.sub(r"<[^>]+>", "", match.group(2)).strip()

        # Skip anchors, javascript, mailto, tel
        if not raw_url or raw_url.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue

        # Normalize URL
        normalized = _normalize_discovered_url(raw_url, base_url)

        # Deduplicate
        if normalized in seen_urls:
            continue
        seen_urls.add(normalized)

        # Classify document type
        doc_type = _classify_document_type(normalized, link_text)

        # Determine relevance
        relevant = _is_relevant_link(normalized, domain)

        links.append(DiscoveredLink(
            url=normalized,
            title=link_text if link_text else None,
            document_type=doc_type,
            is_relevant=relevant,
            metadata={
                "raw_url": raw_url,
                "source_page": base_url,
            },
        ))

    return links


def _extract_document_urls(links: List[DiscoveredLink]) -> List[str]:
    """Extract relevant document URLs from discovered links.

    Filters links to those classified as documents or marked as relevant,
    and returns just the URLs.

    Args:
        links: List of discovered links.

    Returns:
        List of document URLs (deduplicated, order preserved).
    """
    seen: set = set()
    doc_urls: List[str] = []

    for link in links:
        if link.url in seen:
            continue

        # Include if it's a known document type or marked relevant
        if (
            link.document_type != DocumentType.UNKNOWN
            or link.is_relevant
        ):
            doc_urls.append(link.url)
            seen.add(link.url)

    return doc_urls


# ---------------------------------------------------------------------------
# Core interaction function
# ---------------------------------------------------------------------------

async def interact_with_source(
    source: SelectedSource,
    *,
    formats: Optional[List[str]] = None,
    only_main_content: bool = True,
    timeout: Optional[int] = None,
    service: Optional[WebAcquisitionService] = None,
) -> WebInteractionResult:
    """Interact with a selected source and return interaction results.

    Scrapes the source page via the web acquisition service, extracts links,
    classifies documents, and returns a typed, checkpoint-safe result.

    Args:
        source: The selected source to interact with.
        formats: Output formats to request (default: ["markdown", "html"]).
        only_main_content: Extract only main content, skip navigation.
        timeout: Request timeout in seconds.
        service: Optional WebAcquisitionService instance (for testing).

    Returns:
        WebInteractionResult with page content and discovered links.

    Raises:
        WebAcquisitionAuthError: Authentication failed (propagated).
        WebAcquisitionRateLimitError: Rate limit exceeded (propagated).
        WebAcquisitionTimeoutError: Request timed out (propagated).
        WebAcquisitionNetworkError: Network error (propagated).
    """
    logger.info(
        "Interacting with source %s (type=%s, rank=%d)",
        source.normalized_url,
        source.source_type,
        source.selection_rank,
    )

    if service is None:
        service = get_web_acquisition_service()

    if formats is None:
        formats = ["markdown", "html"]

    # Step 1: Scrape the page via WebAcquisitionService
    scrape_result = await service.scrape_url(
        source.normalized_url,
        formats=formats,
        only_main_content=only_main_content,
        timeout=timeout,
    )

    # Step 2: Determine domain for link classification
    domain = source.domain
    if not domain:
        try:
            parsed = urlparse(source.normalized_url)
            domain = parsed.hostname
        except Exception:
            pass

    # Step 3: Extract links from available content
    all_links: List[DiscoveredLink] = []

    if scrape_result.markdown:
        md_links = _extract_links_from_markdown(
            scrape_result.markdown,
            source.normalized_url,
            domain=domain,
        )
        all_links.extend(md_links)

    if scrape_result.html:
        html_links = _extract_links_from_html(
            scrape_result.html,
            source.normalized_url,
            domain=domain,
        )
        # Merge with existing links (deduplicate by URL)
        existing_urls = {link.url for link in all_links}
        for link in html_links:
            if link.url not in existing_urls:
                all_links.append(link)
                existing_urls.add(link.url)

    # Step 4: Extract document URLs from discovered links
    document_urls = _extract_document_urls(all_links)

    # Step 5: Determine final URL from metadata
    final_url = source.normalized_url
    if scrape_result.metadata and scrape_result.metadata.source_url:
        final_url = scrape_result.metadata.source_url

    # Step 6: Determine status
    if scrape_result.success:
        status = WebInteractionStatus.COMPLETED
    else:
        status = WebInteractionStatus.FAILED

    # Step 7: Build result preserving provenance
    result = WebInteractionResult(
        original_url=source.original_url or source.normalized_url,
        final_url=final_url,
        source_type=source.source_type,
        title=(scrape_result.metadata.title if scrape_result.metadata else None) or source.title,
        domain=domain,
        markdown=scrape_result.markdown,
        html=scrape_result.html,
        status=status,
        http_status=(
            scrape_result.metadata.status_code
            if scrape_result.metadata
            else None
        ),
        discovered_links=all_links,
        document_urls=document_urls,
        error=scrape_result.error,
        selection_rank=source.selection_rank,
        selection_reason=source.selection_reason,
        search_provenance=dict(source.search_provenance),
        metadata={
            **source.metadata,
            "interaction_metadata": {
                "total_links_discovered": len(all_links),
                "relevant_links": sum(1 for l in all_links if l.is_relevant),
                "document_urls_count": len(document_urls),
            },
        },
    )

    logger.info(
        "Interaction complete for %s: status=%s, links=%d, documents=%d",
        source.normalized_url,
        status.value,
        len(all_links),
        len(document_urls),
    )

    return result


# ---------------------------------------------------------------------------
# Batch interaction
# ---------------------------------------------------------------------------

async def interact_with_sources_batch(
    sources: List[SelectedSource],
    *,
    max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
    formats: Optional[List[str]] = None,
    only_main_content: bool = True,
    timeout: Optional[int] = None,
) -> WebInteractionBatchResult:
    """Interact with multiple sources with bounded concurrency.

    Processes all sources concurrently up to ``max_concurrency`` limits.
    Output order always matches input order regardless of completion order.
    Each source failure is isolated — one failure does not cancel others.

    Args:
        sources: Ordered list of selected sources to interact with.
        max_concurrency: Maximum concurrent interactions (clamped to [1, 10]).
        formats: Output formats to request.
        only_main_content: Extract only main content.
        timeout: Request timeout in seconds.

    Returns:
        WebInteractionBatchResult with results in input order.
    """
    if not sources:
        return WebInteractionBatchResult(
            status=WebInteractionStatus.COMPLETED,
            results=[],
            total_sources=0,
            successful_sources=0,
            failed_sources=0,
        )

    # Clamp concurrency to safe bounds
    bounded_concurrency = max(1, min(max_concurrency, ABSOLUTE_MAX_CONCURRENCY))

    semaphore = asyncio.Semaphore(bounded_concurrency)
    total = len(sources)

    logger.info(
        "Starting batch web interaction: %d sources, max_concurrency=%d",
        total,
        bounded_concurrency,
    )

    # Track results by index to preserve input order
    results: List[Optional[WebInteractionResult]] = [None] * total
    successful = 0
    failed = 0

    async def _interact_one(index: int, source: SelectedSource) -> None:
        """Interact with a single source within the semaphore."""
        nonlocal successful, failed
        async with semaphore:
            try:
                result = await interact_with_source(
                    source,
                    formats=formats,
                    only_main_content=only_main_content,
                    timeout=timeout,
                )
                results[index] = result
                successful += 1
            except Exception as exc:
                # Per-source failure isolation
                logger.warning(
                    "Web interaction failed for %s: %s",
                    source.normalized_url,
                    exc,
                )
                results[index] = WebInteractionResult(
                    original_url=source.original_url or source.normalized_url,
                    source_type=source.source_type,
                    title=source.title,
                    domain=source.domain,
                    status=WebInteractionStatus.FAILED,
                    error=str(exc),
                    selection_rank=source.selection_rank,
                    selection_reason=source.selection_reason,
                    search_provenance=dict(source.search_provenance),
                    metadata=dict(source.metadata),
                )
                failed += 1

    # Launch all tasks — semaphore bounds actual concurrency
    tasks = [
        asyncio.create_task(_interact_one(i, src))
        for i, src in enumerate(sources)
    ]

    # Wait for all tasks to complete
    await asyncio.gather(*tasks)

    # Determine aggregate status
    if successful == total:
        status = WebInteractionStatus.COMPLETED
    elif failed == total:
        status = WebInteractionStatus.FAILED
    else:
        status = WebInteractionStatus.PARTIAL

    logger.info(
        "Batch web interaction complete: %d/%d successful, status=%s",
        successful,
        total,
        status.value,
    )

    return WebInteractionBatchResult(
        status=status,
        results=results,  # type: ignore[arg-type]
        total_sources=total,
        successful_sources=successful,
        failed_sources=failed,
    )
