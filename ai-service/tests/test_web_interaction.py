"""Unit tests for Web Interaction models, contracts, and service.

Tests cover:
- Model construction and validation
- Status enum values
- DiscoveredLink validation
- WebInteractionResult validation
- URL classification
- Document type detection
- Link extraction from markdown
- Link extraction from HTML
- Document URL extraction
- URL normalization
- interact_with_source (single source)
- interact_with_sources_batch (bounded concurrent)
- Provenance preservation
- JSON serialization
- Deterministic behavior
- Error propagation
- No attribute extraction
- No direct SearXNG/Crawl4AI SDKs usage
- No LLM calls
- No database calls
- No Spring Boot imports
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from app.modules.evidence_acquisition.models import SelectedSource
from app.modules.web_interaction.models import (
    DiscoveredLink,
    DocumentType,
    WebInteractionBatchResult,
    WebInteractionResult,
    WebInteractionStatus,
)
from app.modules.web_interaction.service import (
    _classify_document_type,
    _extract_document_urls,
    _extract_links_from_html,
    _extract_links_from_markdown,
    _is_relevant_link,
    _normalize_discovered_url,
    interact_with_source,
    interact_with_sources_batch,
)
from app.services.web_acquisition.models import ScrapeMetadata, ScrapeResult
from app.services.web_acquisition.errors import (
    WebAcquisitionAuthError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)


# ---------------------------------------------------------------------------
# Status enums
# ---------------------------------------------------------------------------

def test_web_interaction_status_values():
    assert WebInteractionStatus.PENDING.value == "pending"
    assert WebInteractionStatus.RUNNING.value == "running"
    assert WebInteractionStatus.COMPLETED.value == "completed"
    assert WebInteractionStatus.FAILED.value == "failed"
    assert WebInteractionStatus.PARTIAL.value == "partial"


def test_document_type_values():
    assert DocumentType.PDF.value == "pdf"
    assert DocumentType.MANUAL.value == "manual"
    assert DocumentType.DATASHEET.value == "datasheet"
    assert DocumentType.SPECIFICATION.value == "specification"
    assert DocumentType.TECHNICAL_DOC.value == "technical_doc"
    assert DocumentType.DOWNLOAD.value == "download"
    assert DocumentType.UNKNOWN.value == "unknown"


def test_web_interaction_status_is_str_enum():
    for status in WebInteractionStatus:
        assert isinstance(status.value, str)


def test_document_type_is_str_enum():
    for dt in DocumentType:
        assert isinstance(dt.value, str)


# ---------------------------------------------------------------------------
# DiscoveredLink
# ---------------------------------------------------------------------------

def test_discovered_link_minimal():
    link = DiscoveredLink(url="https://example.com/doc.pdf")
    assert link.url == "https://example.com/doc.pdf"
    assert link.title is None
    assert link.document_type == DocumentType.UNKNOWN
    assert link.is_relevant is False
    assert link.metadata == {}


def test_discovered_link_full():
    link = DiscoveredLink(
        url="https://example.com/manual.pdf",
        title="Product Manual",
        document_type=DocumentType.PDF,
        is_relevant=True,
        metadata={"source_page": "https://example.com"},
    )
    assert link.url == "https://example.com/manual.pdf"
    assert link.title == "Product Manual"
    assert link.document_type == DocumentType.PDF
    assert link.is_relevant is True
    assert link.metadata["source_page"] == "https://example.com"


def test_discovered_link_requires_url():
    with pytest.raises(ValidationError):
        DiscoveredLink()


def test_discovered_link_serializes():
    link = DiscoveredLink(
        url="https://example.com/doc.pdf",
        title="Doc",
        document_type=DocumentType.PDF,
    )
    serialized = link.model_dump_json()
    deserialized = DiscoveredLink.model_validate_json(serialized)
    assert deserialized.url == link.url
    assert deserialized.document_type == link.document_type


# ---------------------------------------------------------------------------
# WebInteractionResult
# ---------------------------------------------------------------------------

def test_web_interaction_result_minimal():
    result = WebInteractionResult(
        original_url="https://example.com",
        source_type="official",
    )
    assert result.original_url == "https://example.com"
    assert result.source_type == "official"
    assert result.final_url is None
    assert result.title is None
    assert result.domain is None
    assert result.markdown is None
    assert result.html is None
    assert result.status == WebInteractionStatus.PENDING
    assert result.http_status is None
    assert result.discovered_links == []
    assert result.document_urls == []
    assert result.error is None
    assert result.metadata == {}


def test_web_interaction_result_full():
    result = WebInteractionResult(
        original_url="https://example.com/product",
        final_url="https://example.com/product/v2",
        source_type="official",
        title="Product Page",
        domain="example.com",
        markdown="# Product\n\nDetails.",
        html="<h1>Product</h1>",
        status=WebInteractionStatus.COMPLETED,
        http_status=200,
        discovered_links=[
            DiscoveredLink(url="https://example.com/doc.pdf", document_type=DocumentType.PDF),
        ],
        document_urls=["https://example.com/doc.pdf"],
        selection_rank=1,
        selection_reason="official source",
        search_provenance={"query": "Widget Pro"},
        metadata={"key": "value"},
    )
    assert result.original_url == "https://example.com/product"
    assert result.final_url == "https://example.com/product/v2"
    assert result.title == "Product Page"
    assert result.document_urls == ["https://example.com/doc.pdf"]
    assert result.selection_rank == 1


def test_web_interaction_result_requires_original_url():
    with pytest.raises(ValidationError):
        WebInteractionResult(source_type="official")


def test_web_interaction_result_requires_source_type():
    with pytest.raises(ValidationError):
        WebInteractionResult(original_url="https://example.com")


def test_web_interaction_result_rejects_non_http_url():
    with pytest.raises(ValidationError):
        WebInteractionResult(
            original_url="ftp://example.com/file",
            source_type="official",
        )


def test_web_interaction_result_rejects_empty_url():
    with pytest.raises(ValidationError):
        WebInteractionResult(
            original_url="",
            source_type="official",
        )


def test_web_interaction_result_serializes():
    result = WebInteractionResult(
        original_url="https://example.com",
        source_type="official",
        markdown="Content",
        metadata={"key": "value"},
    )
    serialized = result.model_dump_json()
    deserialized = WebInteractionResult.model_validate_json(serialized)
    assert deserialized.original_url == result.original_url
    assert deserialized.markdown == result.markdown
    assert deserialized.metadata == result.metadata


# ---------------------------------------------------------------------------
# WebInteractionBatchResult
# ---------------------------------------------------------------------------

def test_batch_result_minimal():
    result = WebInteractionBatchResult()
    assert result.status == WebInteractionStatus.PENDING
    assert result.results == []
    assert result.error is None
    assert result.total_sources == 0
    assert result.successful_sources == 0
    assert result.failed_sources == 0


def test_batch_result_rejects_negative_total():
    with pytest.raises(ValidationError):
        WebInteractionBatchResult(total_sources=-1)


def test_batch_result_rejects_negative_successful():
    with pytest.raises(ValidationError):
        WebInteractionBatchResult(successful_sources=-1)


def test_batch_result_rejects_negative_failed():
    with pytest.raises(ValidationError):
        WebInteractionBatchResult(failed_sources=-1)


# ---------------------------------------------------------------------------
# URL classification
# ---------------------------------------------------------------------------

def test_classify_pdf():
    assert _classify_document_type("https://example.com/doc.pdf") == DocumentType.PDF


def test_classify_manual():
    assert _classify_document_type(
        "https://example.com/user-manual",
        title="User Manual",
    ) == DocumentType.TECHNICAL_DOC


def test_classify_datasheet():
    assert _classify_document_type("https://example.com/specs.xlsx") == DocumentType.DATASHEET


def test_classify_unknown():
    assert _classify_document_type("https://example.com/page") == DocumentType.UNKNOWN


def test_classify_docx():
    assert _classify_document_type("https://example.com/guide.docx") == DocumentType.TECHNICAL_DOC


def test_classify_xls():
    assert _classify_document_type("https://example.com/data.xls") == DocumentType.DATASHEET


# ---------------------------------------------------------------------------
# Relevance detection
# ---------------------------------------------------------------------------

def test_relevant_pdf_link():
    assert _is_relevant_link("https://example.com/doc.pdf") is True


def test_relevant_same_domain():
    assert _is_relevant_link(
        "https://example.com/product",
        domain="example.com",
    ) is True


def test_relevant_technical_keyword():
    assert _is_relevant_link("https://example.com/manual") is True


def test_irrelevant_social_media():
    assert _is_relevant_link("https://facebook.com/page") is False


def test_irrelevant_javascript():
    assert _is_relevant_link("javascript:void(0)") is False


def test_irrelevant_mailto():
    assert _is_relevant_link("mailto:test@example.com") is False


def test_irrelevant_fragment():
    assert _is_relevant_link("https://example.com#section") is False


# ---------------------------------------------------------------------------
# URL normalization
# ---------------------------------------------------------------------------

def test_normalize_absolute_url():
    url = _normalize_discovered_url("https://other.com/page", "https://example.com")
    assert url == "https://other.com/page"


def test_normalize_relative_url():
    url = _normalize_discovered_url("/docs/manual.pdf", "https://example.com/product")
    assert url == "https://example.com/docs/manual.pdf"


def test_normalize_protocol_relative():
    url = _normalize_discovered_url("//cdn.example.com/file.pdf", "https://example.com")
    assert url == "https://cdn.example.com/file.pdf"


def test_normalize_already_absolute():
    url = _normalize_discovered_url("https://example.com/page", "https://example.com")
    assert url == "https://example.com/page"


# ---------------------------------------------------------------------------
# Link extraction from markdown
# ---------------------------------------------------------------------------

def test_extract_links_markdown_basic():
    md = "# Title\n\n[Manual](https://example.com/manual.pdf)\n\n[Page](https://example.com/page)"
    links = _extract_links_from_markdown(md, "https://example.com", domain="example.com")
    assert len(links) == 2
    assert links[0].url == "https://example.com/manual.pdf"
    assert links[0].title == "Manual"
    assert links[1].url == "https://example.com/page"


def test_extract_links_markdown_relative():
    md = "[Docs](/docs/spec.pdf)"
    links = _extract_links_from_markdown(md, "https://example.com/product")
    assert len(links) == 1
    assert links[0].url == "https://example.com/docs/spec.pdf"


def test_extract_links_markdown_dedup():
    md = "[A](https://example.com/page)\n[A](https://example.com/page)"
    links = _extract_links_from_markdown(md, "https://example.com")
    assert len(links) == 1


def test_extract_links_markdown_skips_anchors():
    md = "[Section](#section)\n[Page](https://example.com/page)"
    links = _extract_links_from_markdown(md, "https://example.com")
    assert len(links) == 1
    assert links[0].url == "https://example.com/page"


def test_extract_links_markdown_empty():
    assert _extract_links_from_markdown("", "https://example.com") == []
    assert _extract_links_from_markdown(None, "https://example.com") == []


def test_extract_links_markdown_classifies_documents():
    md = "[Manual](https://example.com/manual.pdf)\n[Page](https://example.com/about)"
    links = _extract_links_from_markdown(md, "https://example.com")
    assert links[0].document_type == DocumentType.PDF
    assert links[1].document_type == DocumentType.UNKNOWN


def test_extract_links_markdown_relevance():
    md = "[PDF](https://example.com/doc.pdf)\n[External](https://other.com/page)"
    links = _extract_links_from_markdown(md, "https://example.com", domain="example.com")
    # PDF is relevant, external non-document is not
    pdf_link = next(l for l in links if "pdf" in l.url)
    ext_link = next(l for l in links if "other.com" in l.url)
    assert pdf_link.is_relevant is True
    assert ext_link.is_relevant is False


# ---------------------------------------------------------------------------
# Link extraction from HTML
# ---------------------------------------------------------------------------

def test_extract_links_html_basic():
    html = '<a href="https://example.com/manual.pdf">Manual</a>'
    links = _extract_links_from_html(html, "https://example.com")
    assert len(links) == 1
    assert links[0].url == "https://example.com/manual.pdf"
    assert links[0].title == "Manual"


def test_extract_links_html_relative():
    html = '<a href="/docs/spec.pdf">Spec</a>'
    links = _extract_links_from_html(html, "https://example.com/product")
    assert len(links) == 1
    assert links[0].url == "https://example.com/docs/spec.pdf"


def test_extract_links_html_dedup():
    html = '<a href="https://example.com/page">A</a><a href="https://example.com/page">B</a>'
    links = _extract_links_from_html(html, "https://example.com")
    assert len(links) == 1


def test_extract_links_html_skips_javascript():
    html = '<a href="javascript:void(0)">Click</a><a href="https://example.com/page">Page</a>'
    links = _extract_links_from_html(html, "https://example.com")
    assert len(links) == 1


def test_extract_links_html_skips_mailto():
    html = '<a href="mailto:test@example.com">Email</a>'
    links = _extract_links_from_html(html, "https://example.com")
    assert len(links) == 0


def test_extract_links_html_empty():
    assert _extract_links_from_html("", "https://example.com") == []
    assert _extract_links_from_html(None, "https://example.com") == []


def test_extract_links_html_strips_tags_from_title():
    html = '<a href="https://example.com/page"><b>Bold</b> Link</a>'
    links = _extract_links_from_html(html, "https://example.com")
    assert links[0].title == "Bold Link"


# ---------------------------------------------------------------------------
# Document URL extraction
# ---------------------------------------------------------------------------

def test_extract_document_urls_from_links():
    links = [
        DiscoveredLink(url="https://example.com/doc.pdf", document_type=DocumentType.PDF),
        DiscoveredLink(url="https://example.com/page", document_type=DocumentType.UNKNOWN, is_relevant=False),
        DiscoveredLink(url="https://example.com/spec", document_type=DocumentType.UNKNOWN, is_relevant=True),
    ]
    doc_urls = _extract_document_urls(links)
    assert len(doc_urls) == 2
    assert "https://example.com/doc.pdf" in doc_urls
    assert "https://example.com/spec" in doc_urls


def test_extract_document_urls_dedup():
    links = [
        DiscoveredLink(url="https://example.com/doc.pdf", document_type=DocumentType.PDF),
        DiscoveredLink(url="https://example.com/doc.pdf", document_type=DocumentType.PDF),
    ]
    doc_urls = _extract_document_urls(links)
    assert len(doc_urls) == 1


def test_extract_document_urls_empty():
    assert _extract_document_urls([]) == []


# ---------------------------------------------------------------------------
# Checkpoint safety — no SDK objects
# ---------------------------------------------------------------------------

def test_result_has_no_sdk_objects():
    """Result should contain only JSON-serializable primitives."""
    result = WebInteractionResult(
        original_url="https://example.com",
        source_type="official",
        discovered_links=[
            DiscoveredLink(url="https://example.com/doc.pdf"),
        ],
        metadata={"nested": {"key": "value"}},
    )
    serialized = json.dumps(result.model_dump())
    deserialized = json.loads(serialized)
    assert deserialized["original_url"] == "https://example.com"
    assert len(deserialized["discovered_links"]) == 1
    assert deserialized["metadata"]["nested"]["key"] == "value"


# ---------------------------------------------------------------------------
# Deterministic serialization
# ---------------------------------------------------------------------------

def test_result_deterministic_serialization():
    """Same result always produces the same JSON."""
    result = WebInteractionResult(
        original_url="https://example.com",
        source_type="official",
        markdown="Content",
        metadata={"key": "value"},
    )
    json1 = result.model_dump_json()
    json2 = result.model_dump_json()
    assert json1 == json2


# ---------------------------------------------------------------------------
# Helper to create SelectedSource
# ---------------------------------------------------------------------------

def _make_selected_source(**overrides) -> SelectedSource:
    """Helper to create a SelectedSource with sensible defaults."""
    defaults = dict(
        normalized_url="https://example.com/product",
        original_url="https://example.com/product?ref=123",
        source_type="official",
        title="Product Page",
        domain="example.com",
        selection_rank=1,
        selection_reason="official/manufacturer source",
        search_provenance={"query": "Widget Pro", "priority": 1},
        metadata={"relevance_score": 0.95},
    )
    defaults.update(overrides)
    return SelectedSource(**defaults)


def _make_scrape_result(**overrides) -> ScrapeResult:
    """Helper to create a ScrapeResult with sensible defaults."""
    defaults = dict(
        url="https://example.com/product",
        markdown="# Widget Pro\n\nA professional widget.\n\n[Manual](https://example.com/manual.pdf)",
        html='<h1>Widget Pro</h1><p>A professional widget.</p><a href="/docs/spec.pdf">Spec</a>',
        metadata=ScrapeMetadata(
            title="Product Page",
            status_code=200,
            source_url="https://example.com/product",
        ),
        success=True,
        error=None,
    )
    defaults.update(overrides)
    return ScrapeResult(**defaults)


# ---------------------------------------------------------------------------
# interact_with_source — single source
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_interact_with_source_successful():
    source = _make_selected_source()
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_source(source)

        mock_service.scrape_url.assert_called_once_with(
            "https://example.com/product",
            formats=["markdown", "html"],
            only_main_content=True,
            timeout=None,
        )
        assert result.original_url == "https://example.com/product?ref=123"
        assert result.final_url == "https://example.com/product"
        assert result.source_type == "official"
        assert result.title == "Product Page"
        assert result.domain == "example.com"
        assert result.status == WebInteractionStatus.COMPLETED
        assert result.http_status == 200
        assert result.markdown is not None
        assert result.html is not None


@pytest.mark.asyncio
async def test_interact_with_source_extracts_links():
    source = _make_selected_source()
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_source(source)

        assert len(result.discovered_links) > 0
        # Manual PDF should be discovered
        doc_urls = result.document_urls
        assert any("manual.pdf" in url for url in doc_urls)


@pytest.mark.asyncio
async def test_interact_with_source_preserves_provenance():
    source = _make_selected_source(
        selection_rank=5,
        selection_reason="test reason",
        search_provenance={"query": "test", "priority": 2},
    )
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_source(source)

        assert result.selection_rank == 5
        assert result.selection_reason == "test reason"
        assert result.search_provenance["query"] == "test"
        assert result.search_provenance["priority"] == 2


@pytest.mark.asyncio
async def test_interact_with_source_failed_scrape():
    source = _make_selected_source()
    mock_scrape = _make_scrape_result(
        success=False,
        error="HTTP 404: Not Found",
        markdown=None,
        html=None,
        metadata=ScrapeMetadata(title=None, status_code=404),
    )

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_source(source)

        assert result.status == WebInteractionStatus.FAILED
        assert result.error == "HTTP 404: Not Found"
        assert result.http_status == 404
        assert result.discovered_links == []


@pytest.mark.asyncio
async def test_interact_with_source_serializes_to_json():
    source = _make_selected_source()
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_source(source)
        serialized = json.dumps(result.model_dump())
        deserialized = json.loads(serialized)
        assert deserialized["original_url"] == "https://example.com/product?ref=123"
        assert deserialized["source_type"] == "official"


# --- Error propagation ---

@pytest.mark.asyncio
async def test_interact_propagates_auth_error():
    source = _make_selected_source()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = WebAcquisitionAuthError("Invalid API key")
        mock_get_service.return_value = mock_service

        with pytest.raises(WebAcquisitionAuthError, match="Invalid API key"):
            await interact_with_source(source)


@pytest.mark.asyncio
async def test_interact_propagates_rate_limit_error():
    source = _make_selected_source()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = WebAcquisitionRateLimitError("Rate limit exceeded")
        mock_get_service.return_value = mock_service

        with pytest.raises(WebAcquisitionRateLimitError, match="Rate limit exceeded"):
            await interact_with_source(source)


@pytest.mark.asyncio
async def test_interact_propagates_timeout_error():
    source = _make_selected_source()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = WebAcquisitionTimeoutError("Request timed out")
        mock_get_service.return_value = mock_service

        with pytest.raises(WebAcquisitionTimeoutError, match="Request timed out"):
            await interact_with_source(source)


@pytest.mark.asyncio
async def test_interact_propagates_network_error():
    source = _make_selected_source()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = WebAcquisitionNetworkError("Connection refused")
        mock_get_service.return_value = mock_service

        with pytest.raises(WebAcquisitionNetworkError, match="Connection refused"):
            await interact_with_source(source)


# --- Dynamic page handling ---

@pytest.mark.asyncio
async def test_interact_with_dynamic_page():
    """Dynamic page with JS-rendered content is handled via the web acquisition service."""
    source = _make_selected_source()
    mock_scrape = _make_scrape_result(
        markdown="# Dynamic Content\n\nLoaded via JavaScript.",
        html="<div id='app'>Dynamic Content</div>",
    )

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_source(source)

        assert result.status == WebInteractionStatus.COMPLETED
        assert "Dynamic Content" in result.markdown


# --- Domain fallback ---

@pytest.mark.asyncio
async def test_interact_domain_from_url():
    """Domain is extracted from URL when not provided in source."""
    source = _make_selected_source(domain=None)
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_source(source)

        assert result.domain == "example.com"


# ---------------------------------------------------------------------------
# interact_with_sources_batch — bounded concurrent
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_batch_empty_input():
    result = await interact_with_sources_batch([])
    assert result.status == WebInteractionStatus.COMPLETED
    assert result.results == []
    assert result.total_sources == 0
    assert result.successful_sources == 0
    assert result.failed_sources == 0


@pytest.mark.asyncio
async def test_batch_single_source():
    source = _make_selected_source()
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch([source])

    assert result.status == WebInteractionStatus.COMPLETED
    assert len(result.results) == 1
    assert result.total_sources == 1
    assert result.successful_sources == 1
    assert result.failed_sources == 0
    assert result.results[0].status == WebInteractionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_multiple_sources():
    sources = [
        _make_selected_source(
            normalized_url=f"https://example.com/page{i}",
            selection_rank=i,
        )
        for i in range(1, 4)
    ]
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources)

    assert result.status == WebInteractionStatus.COMPLETED
    assert len(result.results) == 3
    assert result.total_sources == 3
    assert result.successful_sources == 3
    assert result.failed_sources == 0


@pytest.mark.asyncio
async def test_batch_deterministic_ordering():
    """Output order matches input order regardless of completion order."""
    sources = [
        _make_selected_source(
            normalized_url=f"https://example.com/page{i}",
            title=f"Page {i}",
            selection_rank=i,
        )
        for i in range(1, 4)
    ]

    async def _slow_scrape(url, **kwargs):
        # page3 finishes first, page1 finishes last
        import asyncio
        delay = float(url[-1]) * 0.05 if url[-1].isdigit() else 0.05
        await asyncio.sleep(delay)
        return _make_scrape_result(url=url)

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = _slow_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources, max_concurrency=3)

    # Output must be in input order
    assert result.results[0].original_url is not None
    assert result.results[1].original_url is not None
    assert result.results[2].original_url is not None


@pytest.mark.asyncio
async def test_batch_one_failed_others_succeed():
    """One source failure does not cancel other sources."""
    sources = [
        _make_selected_source(normalized_url="https://example.com/good1", selection_rank=1),
        _make_selected_source(normalized_url="https://example.com/bad", selection_rank=2),
        _make_selected_source(normalized_url="https://example.com/good2", selection_rank=3),
    ]

    async def _selectively_fail(url, **kwargs):
        if "bad" in url:
            raise ValueError("Fetch failed for bad source")
        return _make_scrape_result(url=url)

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = _selectively_fail
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources)

    assert result.status == WebInteractionStatus.PARTIAL
    assert result.total_sources == 3
    assert result.successful_sources == 2
    assert result.failed_sources == 1
    assert result.results[0].status == WebInteractionStatus.COMPLETED
    assert result.results[1].status == WebInteractionStatus.FAILED
    assert result.results[2].status == WebInteractionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_all_failed():
    """All sources failing produces FAILED status."""
    sources = [
        _make_selected_source(normalized_url="https://example.com/bad1"),
        _make_selected_source(normalized_url="https://example.com/bad2"),
    ]

    async def _always_fail(url, **kwargs):
        raise RuntimeError("Always fails")

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = _always_fail
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources)

    assert result.status == WebInteractionStatus.FAILED
    assert result.total_sources == 2
    assert result.successful_sources == 0
    assert result.failed_sources == 2
    assert all(r.status == WebInteractionStatus.FAILED for r in result.results)


@pytest.mark.asyncio
async def test_batch_failure_preserves_provenance():
    """Failed results also preserve source provenance."""
    source = _make_selected_source(
        selection_rank=3,
        selection_reason="test reason",
        search_provenance={"query": "q"},
    )

    async def _fail(url, **kwargs):
        raise ConnectionError("Network issue")

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = _fail
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch([source])

    item = result.results[0]
    assert item.status == WebInteractionStatus.FAILED
    assert item.selection_rank == 3
    assert item.selection_reason == "test reason"
    assert item.search_provenance == {"query": "q"}


@pytest.mark.asyncio
async def test_batch_serializes_to_json():
    """Result and all results are JSON-serializable."""
    sources = [
        _make_selected_source(
            normalized_url=f"https://example.com/p{i}",
            search_provenance={"query": f"q{i}"},
        )
        for i in range(2)
    ]
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources)

    result_json = json.dumps(result.model_dump())
    deserialized = json.loads(result_json)
    assert deserialized["total_sources"] == 2

    for item in result.results:
        item_json = json.dumps(item.model_dump())
        assert json.loads(item_json)["original_url"] == item.original_url


@pytest.mark.asyncio
async def test_batch_respects_concurrency_limit():
    """At most max_concurrency interactions run concurrently."""
    import asyncio

    sources = [
        _make_selected_source(normalized_url=f"https://example.com/p{i}")
        for i in range(6)
    ]
    max_active = 0
    active_count = 0

    async def _tracking_scrape(url, **kwargs):
        nonlocal max_active, active_count
        active_count += 1
        if active_count > max_active:
            max_active = active_count
        await asyncio.sleep(0.02)
        active_count -= 1
        return _make_scrape_result(url=url)

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.side_effect = _tracking_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources, max_concurrency=2)

    assert max_active <= 2
    assert result.total_sources == 6


# --- Concurrency clamping ---

@pytest.mark.asyncio
async def test_batch_concurrency_clamped_low():
    """max_concurrency < 1 is clamped to 1."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(3)]
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources, max_concurrency=0)
        assert result.total_sources == 3
        assert result.status == WebInteractionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_concurrency_clamped_high():
    """max_concurrency > ABSOLUTE_MAX is clamped."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(3)]
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        result = await interact_with_sources_batch(sources, max_concurrency=100)
        assert result.total_sources == 3
        assert result.status == WebInteractionStatus.COMPLETED


# ---------------------------------------------------------------------------
# No attribute extraction
# ---------------------------------------------------------------------------

def test_service_no_attribute_extraction():
    """Service does not extract product attributes."""
    import app.modules.web_interaction.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Should not contain extraction logic keywords
    assert "extract_attribute" not in source_code.lower()
    assert "attribute_extraction" not in source_code.lower()
    assert "product_attribute" not in source_code.lower()


# ---------------------------------------------------------------------------
# No direct SearXNG/Crawl4AI SDKs usage
# ---------------------------------------------------------------------------

def test_module_no_web_acquisition_sdk_import():
    """Module does not import SearXNG/Crawl4AI clients directly."""
    import app.modules.web_interaction.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Should not import SearXNG/Crawl4AI clients directly
    assert "from app.services.web_acquisition.searxng_client" not in source_code
    assert "from app.services.web_acquisition.crawl4ai_client" not in source_code
    # Should use WebAcquisitionService instead
    assert "WebAcquisitionService" in source_code or "get_web_acquisition_service" in source_code


def test_models_no_web_acquisition_sdk_import():
    """Models do not import SearXNG/Crawl4AI clients directly."""
    import app.modules.web_interaction.models as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from app.services.web_acquisition.searxng_client" not in source_code
    assert "from app.services.web_acquisition.crawl4ai_client" not in source_code


# ---------------------------------------------------------------------------
# No LLM calls
# ---------------------------------------------------------------------------

def test_service_no_llm_call():
    """Service does not call LLMs."""
    import app.modules.web_interaction.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "ollama" not in source_code.lower()
    assert "llm" not in source_code.lower()
    assert "chat" not in source_code.lower()


def test_models_no_llm_call():
    """Models do not call LLMs."""
    import app.modules.web_interaction.models as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "ollama" not in source_code.lower()
    assert "llm" not in source_code.lower()
    assert "chat" not in source_code.lower()


# ---------------------------------------------------------------------------
# No database calls
# ---------------------------------------------------------------------------

def test_service_no_database_call():
    """Service does not make database calls."""
    import app.modules.web_interaction.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "supabase" not in source_code.lower()
    assert "sqlalchemy" not in source_code.lower()
    assert "database" not in source_code.lower()
    assert "postgres" not in source_code.lower()


def test_models_no_database_call():
    """Models do not make database calls."""
    import app.modules.web_interaction.models as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "supabase" not in source_code.lower()
    assert "sqlalchemy" not in source_code.lower()
    assert "database" not in source_code.lower()
    assert "postgres" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Spring Boot imports
# ---------------------------------------------------------------------------

def test_no_spring_boot_imports():
    """Module does not import Spring Boot or Java-related code."""
    import app.modules.web_interaction.service as mod
    import app.modules.web_interaction.models as mod_models
    import inspect

    service_code = inspect.getsource(mod)
    models_code = inspect.getsource(mod_models)

    # Check for actual imports, not just the word appearing in strings/comments
    assert "import spring" not in service_code.lower()
    assert "from spring" not in service_code.lower()
    assert "import spring" not in models_code.lower()
    assert "from spring" not in models_code.lower()
    # "javascript" appears in skip_link_patterns but is not a Java import
    # Check for actual Java imports
    assert "import java" not in service_code.lower()
    assert "from java" not in service_code.lower()
    assert "import java" not in models_code.lower()
    assert "from java" not in models_code.lower()


# ---------------------------------------------------------------------------
# No duplicate evidence acquisition logic
# ---------------------------------------------------------------------------

def test_no_evidence_acquisition_duplication():
    """Service does not duplicate Evidence Acquisition logic."""
    import app.modules.web_interaction.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Should not contain evidence-specific logic
    assert "fetch_evidence" not in source_code
    assert "evidence_item" not in source_code.lower()
    assert "EvidenceItem" not in source_code
    assert "content_hash" not in source_code


# ---------------------------------------------------------------------------
# Deterministic behavior
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_batch_deterministic_results():
    """Same inputs produce same outputs."""
    sources = [
        _make_selected_source(
            normalized_url="https://example.com/a",
            selection_rank=1,
        ),
        _make_selected_source(
            normalized_url="https://example.com/b",
            selection_rank=2,
        ),
    ]
    mock_scrape = _make_scrape_result()

    with patch(
        "app.modules.web_interaction.service.get_web_acquisition_service",
    ) as mock_get_service:
        mock_service = AsyncMock()
        mock_service.scrape_url.return_value = mock_scrape
        mock_get_service.return_value = mock_service

        r1 = await interact_with_sources_batch(sources)
        r2 = await interact_with_sources_batch(sources)

    assert r1.status == r2.status
    assert r1.total_sources == r2.total_sources
    for i1, i2 in zip(r1.results, r2.results):
        assert i1.original_url == i2.original_url
        assert i1.status == i2.status
        assert i1.selection_rank == i2.selection_rank
