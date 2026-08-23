"""Provider-independent data models for web acquisition.

These models are the stable application-level contract between the
LangGraph pipeline and the web acquisition boundary (SearXNG + Crawl4AI).
They are deliberately neutral: no SearXNG or Crawl4AI SDK types leak into
downstream modules.

All models are Pydantic v2 models for JSON serialization, validation,
and checkpoint safety.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


def _utc_now() -> str:
    """Current UTC time as ISO-8601 (provenance timestamps)."""
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Search results
# ---------------------------------------------------------------------------

class SearchResult(BaseModel):
    """A single normalized web search result.

    Attributes:
        url: The result URL.
        title: Result title (if available).
        description: Result snippet/description (if available).
        position: Rank in the search results (1-based).
        category: Source/category label from the engine when available.
        source: Engine/source name that produced this result.
        extra: Additional engine-specific metadata.
    """

    url: str = Field(..., description="Result URL")
    title: Optional[str] = Field(None, description="Result title")
    description: Optional[str] = Field(None, description="Result snippet")
    position: Optional[int] = Field(None, description="1-based rank in results")
    category: Optional[str] = Field(None, description="Category/source label")
    source: Optional[str] = Field(None, description="Engine name")
    extra: Dict[str, Any] = Field(default_factory=dict, description="Extra metadata")


class SearchData(BaseModel):
    """Normalized search results grouped by source type.

    Mirrors the prior Firecrawl ``SearchData`` contract so downstream
    callers (e.g. Source Discovery) keep working unchanged.
    """

    web: List[SearchResult] = Field(default_factory=list, description="Web results")
    news: List[SearchResult] = Field(default_factory=list, description="News results")
    images: List[SearchResult] = Field(default_factory=list, description="Image results")


# ---------------------------------------------------------------------------
# Scraping / extraction
# ---------------------------------------------------------------------------

class ScrapeMetadata(BaseModel):
    """Metadata from a scraped page."""

    title: Optional[str] = None
    description: Optional[str] = None
    language: Optional[str] = None
    source_url: Optional[str] = None
    final_url: Optional[str] = None
    status_code: Optional[int] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class DiscoveredLink(BaseModel):
    """A link discovered on a scraped page."""

    url: str = Field(..., description="Link URL")
    title: Optional[str] = Field(None, description="Link text/title")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Extra metadata")


class ScrapeResult(BaseModel):
    """Normalized result of a web extraction operation.

    Preserves the fields required by downstream consumers (Source
    Discovery fetcher, Web Interaction, Evidence Acquisition).

    Attributes:
        url: The URL that was requested.
        markdown: Page content in markdown (when available).
        html: Page content in HTML (when requested/available).
        metadata: Page metadata (title, status code, redirects, ...).
        success: Whether extraction succeeded.
        error: Error message when extraction failed.
        discovered_links: Links discovered on the page.
        acquired_at: ISO-8601 acquisition timestamp.
        extra: Additional provider metadata.
    """

    url: str = Field(..., description="Requested URL")
    markdown: Optional[str] = Field(None, description="Markdown content")
    html: Optional[str] = Field(None, description="HTML content")
    metadata: Optional[ScrapeMetadata] = Field(None, description="Page metadata")
    success: bool = Field(True, description="Extraction success flag")
    error: Optional[str] = Field(None, description="Error message")
    artifacts: List[Dict[str, Any]] = Field(default_factory=list, description="Extracted artifact URLs and metadata")
    discovered_links: List[DiscoveredLink] = Field(
        default_factory=list, description="Links discovered on the page"
    )
    acquired_at: str = Field(default_factory=_utc_now, description="Acquisition timestamp")
    extra: Dict[str, Any] = Field(default_factory=dict, description="Extra metadata")


class CrawlResult(BaseModel):
    """Normalized result of an explicit crawl operation.

    Attributes:
        job_id: Provider crawl job identifier (if available).
        status: Crawl status (pending, completed, failed, cancelled).
        pages: Number of pages crawled/completed.
        total: Total pages to crawl.
        results: Individual extraction results for crawled pages.
        error: Error message when the crawl failed.
    """

    job_id: Optional[str] = Field(None, description="Crawl job identifier")
    status: str = Field("unknown", description="Crawl status")
    pages: int = Field(0, description="Pages completed")
    total: int = Field(0, description="Total pages")
    results: List[ScrapeResult] = Field(default_factory=list, description="Page results")
    error: Optional[str] = Field(None, description="Error message")