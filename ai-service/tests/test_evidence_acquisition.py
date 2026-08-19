"""Unit tests for Evidence Acquisition state, contracts, and fetcher.

Tests cover:
- State construction
- Required identifiers
- SelectedSource validation
- EvidenceItem validation
- Status values
- Serialization/deserialization
- Invalid URL rejection
- Negative count rejection
- Preservation of provenance
- No web acquisition SDK objects in state
- Deterministic JSON serialization
- Single-source fetcher (Step 7B)
- FetchedSource → EvidenceItem mapping
- Content hash determinism
- Error propagation
"""
import json
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.evidence_acquisition.state import (
    EvidenceAcquisitionState,
    create_initial_state,
    state_to_result,
)


# ---------------------------------------------------------------------------
# Status enums
# ---------------------------------------------------------------------------

def test_evidence_acquisition_status_values():
    assert EvidenceAcquisitionStatus.PENDING.value == "pending"
    assert EvidenceAcquisitionStatus.RUNNING.value == "running"
    assert EvidenceAcquisitionStatus.COMPLETED.value == "completed"
    assert EvidenceAcquisitionStatus.FAILED.value == "failed"
    assert EvidenceAcquisitionStatus.PARTIAL.value == "partial"


def test_evidence_item_status_values():
    assert EvidenceItemStatus.SUCCESS.value == "success"
    assert EvidenceItemStatus.FAILED.value == "failed"
    assert EvidenceItemStatus.SKIPPED.value == "skipped"


def test_evidence_acquisition_status_is_str_enum():
    for status in EvidenceAcquisitionStatus:
        assert isinstance(status.value, str)


def test_evidence_item_status_is_str_enum():
    for status in EvidenceItemStatus:
        assert isinstance(status.value, str)


# ---------------------------------------------------------------------------
# SelectedSource
# ---------------------------------------------------------------------------

def test_selected_source_minimal():
    src = SelectedSource(
        normalized_url="https://example.com",
        source_type="official",
        selection_rank=1,
        selection_reason="official/manufacturer source",
    )
    assert src.normalized_url == "https://example.com"
    assert src.source_type == "official"
    assert src.selection_rank == 1
    assert src.original_url is None
    assert src.title is None
    assert src.domain is None
    assert src.search_provenance == {}
    assert src.metadata == {}


def test_selected_source_full():
    src = SelectedSource(
        normalized_url="https://www.example.com/product",
        original_url="https://www.example.com/product?ref=123",
        source_type="documentation",
        title="Product Datasheet",
        domain="example.com",
        selection_rank=2,
        selection_reason="technical documentation; high relevance",
        search_provenance={"query": "Widget Pro datasheet", "priority": 1},
        metadata={"relevance_score": 0.95},
    )
    assert src.normalized_url == "https://www.example.com/product"
    assert src.original_url == "https://www.example.com/product?ref=123"
    assert src.source_type == "documentation"
    assert src.title == "Product Datasheet"
    assert src.domain == "example.com"
    assert src.search_provenance["query"] == "Widget Pro datasheet"
    assert src.metadata["relevance_score"] == 0.95


def test_selected_source_requires_normalized_url():
    with pytest.raises(ValidationError):
        SelectedSource(
            source_type="official",
            selection_rank=1,
            selection_reason="test",
        )


def test_selected_source_requires_source_type():
    with pytest.raises(ValidationError):
        SelectedSource(
            normalized_url="https://example.com",
            selection_rank=1,
            selection_reason="test",
        )


def test_selected_source_requires_selection_rank():
    with pytest.raises(ValidationError):
        SelectedSource(
            normalized_url="https://example.com",
            source_type="official",
            selection_reason="test",
        )


def test_selected_source_requires_selection_reason():
    with pytest.raises(ValidationError):
        SelectedSource(
            normalized_url="https://example.com",
            source_type="official",
            selection_rank=1,
        )


def test_selected_source_rejects_non_http_url():
    with pytest.raises(ValidationError):
        SelectedSource(
            normalized_url="ftp://example.com/file",
            source_type="official",
            selection_rank=1,
            selection_reason="test",
        )


def test_selected_source_rejects_empty_url():
    with pytest.raises(ValidationError):
        SelectedSource(
            normalized_url="",
            source_type="official",
            selection_rank=1,
            selection_reason="test",
        )


def test_selected_source_serializes():
    src = SelectedSource(
        normalized_url="https://example.com",
        source_type="official",
        selection_rank=1,
        selection_reason="official source",
        domain="example.com",
    )
    serialized = src.model_dump_json()
    deserialized = SelectedSource.model_validate_json(serialized)
    assert deserialized.normalized_url == src.normalized_url
    assert deserialized.source_type == src.source_type
    assert deserialized.selection_rank == src.selection_rank
    assert deserialized.selection_reason == src.selection_reason
    assert deserialized.domain == src.domain


# ---------------------------------------------------------------------------
# EvidenceItem
# ---------------------------------------------------------------------------

def test_evidence_item_minimal():
    item = EvidenceItem(
        source_url="https://example.com",
        source_type="official",
    )
    assert item.source_url == "https://example.com"
    assert item.source_type == "official"
    assert item.status == EvidenceItemStatus.SUCCESS
    assert item.markdown is None
    assert item.html is None
    assert item.content_hash is None
    assert item.error is None
    assert item.metadata == {}


def test_evidence_item_full():
    item = EvidenceItem(
        source_url="https://example.com/product",
        source_type="official",
        title="Product Page",
        domain="example.com",
        markdown="# Product\n\nDetails here.",
        html="<h1>Product</h1><p>Details here.</p>",
        content_hash="abc123def456",
        status=EvidenceItemStatus.SUCCESS,
        http_status=200,
        content_length=1024,
        acquired_at="2025-01-15T10:30:00Z",
        selection_rank=1,
        selection_reason="official source",
        search_provenance={"query": "Widget Pro"},
        metadata={"crawl_time_ms": 1500},
    )
    assert item.source_url == "https://example.com/product"
    assert item.markdown == "# Product\n\nDetails here."
    assert item.content_hash == "abc123def456"
    assert item.http_status == 200
    assert item.content_length == 1024
    assert item.acquired_at == "2025-01-15T10:30:00Z"
    assert item.search_provenance["query"] == "Widget Pro"
    assert item.metadata["crawl_time_ms"] == 1500


def test_evidence_item_requires_source_url():
    with pytest.raises(ValidationError):
        EvidenceItem(source_type="official")


def test_evidence_item_requires_source_type():
    with pytest.raises(ValidationError):
        EvidenceItem(source_url="https://example.com")


def test_evidence_item_default_status():
    item = EvidenceItem(
        source_url="https://example.com",
        source_type="official",
    )
    assert item.status == EvidenceItemStatus.SUCCESS


def test_evidence_item_failed_status():
    item = EvidenceItem(
        source_url="https://example.com",
        source_type="official",
        status=EvidenceItemStatus.FAILED,
        error="Connection timeout",
    )
    assert item.status == EvidenceItemStatus.FAILED
    assert item.error == "Connection timeout"


def test_evidence_item_serializes():
    item = EvidenceItem(
        source_url="https://example.com",
        source_type="official",
        markdown="Content",
        content_hash="hash123",
        status=EvidenceItemStatus.SUCCESS,
    )
    serialized = item.model_dump_json()
    deserialized = EvidenceItem.model_validate_json(serialized)
    assert deserialized.source_url == item.source_url
    assert deserialized.markdown == item.markdown
    assert deserialized.content_hash == item.content_hash
    assert deserialized.status == item.status


def test_evidence_item_deterministic_serialization():
    """Same model always produces the same JSON."""
    item = EvidenceItem(
        source_url="https://example.com",
        source_type="official",
        markdown="Content",
        metadata={"key": "value"},
    )
    json1 = item.model_dump_json()
    json2 = item.model_dump_json()
    assert json1 == json2


# ---------------------------------------------------------------------------
# State construction
# ---------------------------------------------------------------------------

def test_create_initial_state_minimal():
    state = create_initial_state(thread_id="thread-1")
    assert state["thread_id"] == "thread-1"
    assert state["job_id"] is None
    assert state["project_id"] is None
    assert state["product_id"] is None
    assert state["selected_sources"] == []
    assert state["evidence_items"] == []
    assert state["status"] == "pending"
    assert state["error"] is None
    assert state["total_sources"] == 0
    assert state["successful_sources"] == 0
    assert state["failed_sources"] == 0


def test_create_initial_state_full():
    sources = [
        SelectedSource(
            normalized_url="https://example.com",
            source_type="official",
            selection_rank=1,
            selection_reason="official source",
        ),
        SelectedSource(
            normalized_url="https://docs.example.com",
            source_type="documentation",
            selection_rank=2,
            selection_reason="technical documentation",
        ),
    ]
    state = create_initial_state(
        thread_id="thread-2",
        job_id="job-1",
        project_id="proj-1",
        product_id="prod-1",
        selected_sources=sources,
    )
    assert state["thread_id"] == "thread-2"
    assert state["job_id"] == "job-1"
    assert state["project_id"] == "proj-1"
    assert state["product_id"] == "prod-1"
    assert len(state["selected_sources"]) == 2
    assert state["total_sources"] == 2
    assert state["status"] == "pending"


def test_create_initial_state_selected_sources_serialized():
    """Selected sources are stored as dicts in state."""
    sources = [
        SelectedSource(
            normalized_url="https://example.com",
            source_type="official",
            selection_rank=1,
            selection_reason="test",
        ),
    ]
    state = create_initial_state(thread_id="t1", selected_sources=sources)
    assert isinstance(state["selected_sources"][0], dict)
    assert state["selected_sources"][0]["normalized_url"] == "https://example.com"


# ---------------------------------------------------------------------------
# state_to_result
# ---------------------------------------------------------------------------

def test_state_to_result_empty():
    state = create_initial_state(thread_id="t1")
    result = state_to_result(state)
    assert result.status == EvidenceAcquisitionStatus.PENDING
    assert result.evidence_items == []
    assert result.total_sources == 0
    assert result.successful_sources == 0
    assert result.failed_sources == 0


def test_state_to_result_with_evidence():
    state = create_initial_state(thread_id="t1")
    state["status"] = "completed"
    state["evidence_items"] = [
        EvidenceItem(
            source_url="https://example.com",
            source_type="official",
            markdown="Content",
        ).model_dump(),
    ]
    state["successful_sources"] = 1
    state["total_sources"] = 1

    result = state_to_result(state)
    assert result.status == EvidenceAcquisitionStatus.COMPLETED
    assert len(result.evidence_items) == 1
    assert result.evidence_items[0].source_url == "https://example.com"
    assert result.successful_sources == 1


def test_state_to_result_preserves_provenance():
    state = create_initial_state(thread_id="t1")
    state["status"] = "completed"
    state["evidence_items"] = [
        EvidenceItem(
            source_url="https://example.com",
            source_type="official",
            selection_rank=1,
            selection_reason="official source",
            search_provenance={"query": "Widget Pro", "priority": 1},
        ).model_dump(),
    ]

    result = state_to_result(state)
    item = result.evidence_items[0]
    assert item.selection_rank == 1
    assert item.selection_reason == "official source"
    assert item.search_provenance["query"] == "Widget Pro"
    assert item.search_provenance["priority"] == 1


# ---------------------------------------------------------------------------
# EvidenceAcquisitionResult
# ---------------------------------------------------------------------------

def test_evidence_acquisition_result_minimal():
    result = EvidenceAcquisitionResult()
    assert result.status == EvidenceAcquisitionStatus.PENDING
    assert result.evidence_items == []
    assert result.error is None
    assert result.total_sources == 0
    assert result.successful_sources == 0
    assert result.failed_sources == 0


def test_evidence_acquisition_result_full():
    result = EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.COMPLETED,
        evidence_items=[
            EvidenceItem(
                source_url="https://example.com",
                source_type="official",
            ),
        ],
        total_sources=5,
        successful_sources=4,
        failed_sources=1,
    )
    assert result.status == EvidenceAcquisitionStatus.COMPLETED
    assert len(result.evidence_items) == 1
    assert result.total_sources == 5
    assert result.successful_sources == 4
    assert result.failed_sources == 1


# ---------------------------------------------------------------------------
# Checkpoint safety — no SDK objects
# ---------------------------------------------------------------------------

def test_state_has_no_sdk_objects():
    """State should contain only JSON-serializable primitives."""
    state = create_initial_state(
        thread_id="t1",
        selected_sources=[
            SelectedSource(
                normalized_url="https://example.com",
                source_type="official",
                selection_rank=1,
                selection_reason="test",
            ),
        ],
    )

    # Should serialize to JSON without errors
    serialized = json.dumps(state)
    deserialized = json.loads(serialized)
    assert deserialized["thread_id"] == "t1"
    assert len(deserialized["selected_sources"]) == 1
    assert deserialized["selected_sources"][0]["normalized_url"] == "https://example.com"


def test_evidence_item_has_no_sdk_objects():
    """EvidenceItem should contain only JSON-serializable primitives."""
    item = EvidenceItem(
        source_url="https://example.com",
        source_type="official",
        markdown="Content",
        metadata={"nested": {"key": "value"}},
    )
    serialized = json.dumps(item.model_dump())
    deserialized = json.loads(serialized)
    assert deserialized["source_url"] == "https://example.com"
    assert deserialized["metadata"]["nested"]["key"] == "value"


# ---------------------------------------------------------------------------
# Negative count rejection
# ---------------------------------------------------------------------------

def test_evidence_acquisition_result_rejects_negative_total():
    with pytest.raises(ValidationError):
        EvidenceAcquisitionResult(total_sources=-1)


def test_evidence_acquisition_result_rejects_negative_successful():
    with pytest.raises(ValidationError):
        EvidenceAcquisitionResult(successful_sources=-1)


def test_evidence_acquisition_result_rejects_negative_failed():
    with pytest.raises(ValidationError):
        EvidenceAcquisitionResult(failed_sources=-1)


# ---------------------------------------------------------------------------
# Deterministic serialization
# ---------------------------------------------------------------------------

def test_state_deterministic_serialization():
    """Same state always produces the same JSON."""
    state = create_initial_state(
        thread_id="t1",
        selected_sources=[
            SelectedSource(
                normalized_url="https://example.com",
                source_type="official",
                selection_rank=1,
                selection_reason="test",
            ),
        ],
    )
    json1 = json.dumps(state)
    json2 = json.dumps(state)
    assert json1 == json2


def test_result_deterministic_serialization():
    """Same result always produces the same JSON."""
    result = EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.COMPLETED,
        evidence_items=[
            EvidenceItem(
                source_url="https://example.com",
                source_type="official",
            ),
        ],
        total_sources=1,
        successful_sources=1,
    )
    json1 = result.model_dump_json()
    json2 = result.model_dump_json()
    assert json1 == json2


# ---------------------------------------------------------------------------
# Step 7B — Single-source fetcher
# ---------------------------------------------------------------------------

from app.modules.evidence_acquisition.fetcher import (
    _content_hash,
    _fetched_to_evidence,
    fetch_evidence,
)
from app.modules.source_discovery.fetcher import FetchedSource
from app.services.web_acquisition.errors import (
    WebAcquisitionAuthError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)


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


def _make_fetched_source(**overrides) -> FetchedSource:
    """Helper to create a FetchedSource with sensible defaults."""
    defaults = dict(
        url="https://example.com/product",
        original_url="https://example.com/product?ref=123",
        title="Product Page",
        markdown="# Widget Pro\n\nA professional widget.",
        html="<h1>Widget Pro</h1><p>A professional widget.</p>",
        domain="example.com",
        status_code=200,
        success=True,
        error=None,
        metadata={},
    )
    defaults.update(overrides)
    return FetchedSource(**defaults)


# --- content_hash ---

def test_content_hash_deterministic():
    h1 = _content_hash("hello world")
    h2 = _content_hash("hello world")
    assert h1 == h2
    assert h1 == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"


def test_content_hash_different_for_different_content():
    h1 = _content_hash("content A")
    h2 = _content_hash("content B")
    assert h1 != h2


def test_content_hash_none_for_empty():
    assert _content_hash(None) is None
    assert _content_hash("") is None


# --- _fetched_to_evidence mapping ---

def test_fetched_to_evidence_maps_basic_fields():
    source = _make_selected_source()
    fetched = _make_fetched_source()
    item = _fetched_to_evidence(fetched, source)

    assert item.source_url == "https://example.com/product"
    assert item.source_type == "official"
    assert item.title == "Product Page"
    assert item.domain == "example.com"
    assert item.markdown == "# Widget Pro\n\nA professional widget."
    assert item.html == "<h1>Widget Pro</h1><p>A professional widget.</p>"


def test_fetched_to_evidence_content_hash():
    source = _make_selected_source()
    fetched = _make_fetched_source()
    item = _fetched_to_evidence(fetched, source)

    expected_hash = _content_hash("# Widget Pro\n\nA professional widget.")
    assert item.content_hash == expected_hash
    assert item.content_length == len("# Widget Pro\n\nA professional widget.")


def test_fetched_to_evidence_acquired_at():
    source = _make_selected_source()
    fetched = _make_fetched_source()
    item = _fetched_to_evidence(fetched, source)

    assert item.acquired_at is not None
    assert "T" in item.acquired_at  # ISO-8601 format


def test_fetched_to_evidence_http_status():
    source = _make_selected_source()
    fetched = _make_fetched_source(status_code=201)
    item = _fetched_to_evidence(fetched, source)
    assert item.http_status == 201


def test_fetched_to_evidence_provenance():
    source = _make_selected_source(
        selection_rank=3,
        selection_reason="high relevance",
        search_provenance={"query": "test query", "priority": 2},
    )
    fetched = _make_fetched_source()
    item = _fetched_to_evidence(fetched, source)

    assert item.selection_rank == 3
    assert item.selection_reason == "high relevance"
    assert item.search_provenance["query"] == "test query"
    assert item.search_provenance["priority"] == 2


def test_fetched_to_evidence_metadata_preserved():
    source = _make_selected_source(
        metadata={"relevance_score": 0.95, "brand_match": True},
    )
    fetched = _make_fetched_source(
        metadata={"crawl_time_ms": 1500},
    )
    item = _fetched_to_evidence(fetched, source)

    assert item.metadata["relevance_score"] == 0.95
    assert item.metadata["brand_match"] is True
    assert item.metadata["crawl_time_ms"] == 1500
    assert item.metadata["original_url"] == "https://example.com/product?ref=123"


def test_fetched_to_evidence_failed_fetch():
    source = _make_selected_source()
    fetched = _make_fetched_source(
        success=False,
        error="HTTP 404: Not Found",
        markdown=None,
        html=None,
        status_code=404,
    )
    item = _fetched_to_evidence(fetched, source)

    assert item.status == EvidenceItemStatus.FAILED
    assert item.error == "HTTP 404: Not Found"
    assert item.http_status == 404
    assert item.markdown is None
    assert item.content_hash is None
    assert item.content_length is None


def test_fetched_to_evidence_title_fallback():
    """When fetched has no title, source title is used."""
    source = _make_selected_source(title="Fallback Title")
    fetched = _make_fetched_source(title=None)
    item = _fetched_to_evidence(fetched, source)
    assert item.title == "Fallback Title"


def test_fetched_to_evidence_domain_fallback():
    """When fetched has no domain, source domain is used."""
    source = _make_selected_source(domain="fallback.com")
    fetched = _make_fetched_source(domain=None)
    item = _fetched_to_evidence(fetched, source)
    assert item.domain == "fallback.com"


def test_fetched_to_evidence_empty_content():
    source = _make_selected_source()
    fetched = _make_fetched_source(markdown="", html="")
    item = _fetched_to_evidence(fetched, source)
    assert item.content_hash is None
    assert item.content_length == 0


# --- fetch_evidence async ---

@pytest.mark.asyncio
async def test_fetch_evidence_successful():
    source = _make_selected_source()
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ) as mock_fetch:
        item = await fetch_evidence(source)

        mock_fetch.assert_called_once_with(
            "https://example.com/product",
            formats=None,
            only_main_content=True,
            timeout=None,
        )
        assert item.source_url == "https://example.com/product"
        assert item.source_type == "official"
        assert item.status == EvidenceItemStatus.SUCCESS
        assert item.selection_rank == 1
        assert item.selection_reason == "official/manufacturer source"


@pytest.mark.asyncio
async def test_fetch_evidence_preserves_provenance():
    source = _make_selected_source(
        selection_rank=5,
        selection_reason="test reason",
        search_provenance={"query": "test"},
    )
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        item = await fetch_evidence(source)
        assert item.selection_rank == 5
        assert item.selection_reason == "test reason"
        assert item.search_provenance["query"] == "test"


@pytest.mark.asyncio
async def test_fetch_evidence_serializes_to_json():
    source = _make_selected_source()
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        item = await fetch_evidence(source)
        serialized = json.dumps(item.model_dump())
        deserialized = json.loads(serialized)
        assert deserialized["source_url"] == "https://example.com/product"
        assert deserialized["source_type"] == "official"
        assert deserialized["selection_rank"] == 1


# --- storage wiring (G1) ---

@pytest.mark.asyncio
async def test_fetch_evidence_stores_successful_evidence():
    """Successful evidence is persisted and the key is recorded on the item."""
    from app.modules.evidence_intelligence.rag_indexing import (
        _generate_evidence_storage_key,
    )
    from app.services.storage.service import StorageService

    source = _make_selected_source()
    mock_fetched = _make_fetched_source()
    storage = StorageService()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        item = await fetch_evidence(source, storage_service=storage)

    assert item.status == EvidenceItemStatus.SUCCESS
    assert item.metadata["storage_key"]

    stored = await storage.get(item.metadata["storage_key"])
    assert stored.success
    assert stored.data == item.markdown.encode("utf-8")
    assert stored.content_type == "text/markdown"

    # Acquisition and RAG indexing must resolve the exact same key.
    assert _generate_evidence_storage_key(item) == item.metadata["storage_key"]


@pytest.mark.asyncio
async def test_fetch_evidence_does_not_store_failed_evidence():
    """Failed evidence is never persisted to storage."""
    from app.services.storage.service import StorageService

    source = _make_selected_source()
    mock_fetched = _make_fetched_source(
        success=False,
        error="404 Not Found",
        markdown=None,
        html=None,
        status_code=404,
    )
    storage = StorageService()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        item = await fetch_evidence(source, storage_service=storage)

    assert item.status == EvidenceItemStatus.FAILED
    assert "storage_key" not in item.metadata
    assert storage._memory.list_keys() == []


@pytest.mark.asyncio
async def test_fetch_evidence_storage_failure_retains_evidence():
    """A storage put failure must not turn successful evidence into a failure."""
    from app.services.storage.service import StorageService

    source = _make_selected_source()
    mock_fetched = _make_fetched_source()

    storage = StorageService()
    original_put = storage.put

    async def _failing_put(*args, **kwargs):
        return await original_put(*args, **kwargs)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ), patch.object(storage, "put", side_effect=RuntimeError("boom")):
        item = await fetch_evidence(source, storage_service=storage)

    assert item.status == EvidenceItemStatus.SUCCESS
    assert "storage_key" not in item.metadata


# --- Error propagation ---

@pytest.mark.asyncio
async def test_fetch_evidence_propagates_auth_error():
    source = _make_selected_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        side_effect=WebAcquisitionAuthError("Invalid API key"),
    ):
        with pytest.raises(WebAcquisitionAuthError, match="Invalid API key"):
            await fetch_evidence(source)


@pytest.mark.asyncio
async def test_fetch_evidence_propagates_rate_limit_error():
    source = _make_selected_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        side_effect=WebAcquisitionRateLimitError("Rate limit exceeded"),
    ):
        with pytest.raises(WebAcquisitionRateLimitError, match="Rate limit exceeded"):
            await fetch_evidence(source)


@pytest.mark.asyncio
async def test_fetch_evidence_propagates_timeout_error():
    source = _make_selected_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        side_effect=WebAcquisitionTimeoutError("Request timed out"),
    ):
        with pytest.raises(WebAcquisitionTimeoutError, match="Request timed out"):
            await fetch_evidence(source)


@pytest.mark.asyncio
async def test_fetch_evidence_propagates_network_error():
    source = _make_selected_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        side_effect=WebAcquisitionNetworkError("Connection refused"),
    ):
        with pytest.raises(WebAcquisitionNetworkError, match="Connection refused"):
            await fetch_evidence(source)


# --- Behavioral guarantees ---

@pytest.mark.asyncio
async def test_fetch_evidence_no_duplicate_retry():
    """fetch_evidence calls fetch_source once — no retry wrapper."""
    source = _make_selected_source()
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ) as mock_fetch:
        await fetch_evidence(source)
        assert mock_fetch.call_count == 1


@pytest.mark.asyncio
async def test_fetch_evidence_no_llm_call():
    """fetch_evidence does not import or call any LLM/Ollama client."""
    import app.modules.evidence_acquisition.fetcher as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "ollama" not in source_code.lower()
    assert "llm" not in source_code.lower()
    assert "chat" not in source_code.lower()


@pytest.mark.asyncio
async def test_fetch_evidence_no_duplicate_langfuse():
    """fetch_evidence does not create Langfuse observations."""
    import app.modules.evidence_acquisition.fetcher as mod
    import inspect

    source = inspect.getsource(mod)
    # Check there are no Langfuse imports or observation calls in actual code
    # (docstring mentions of Langfuse in "does NOT" lists are acceptable)
    code_lines = [
        line for line in source.split("\n")
        if line.strip()
        and not line.strip().startswith("#")
        and not line.strip().startswith('"""')
        and not line.strip().startswith("'")
    ]
    code_only = "\n".join(code_lines)
    assert "from app.services.observability" not in code_only
    assert "start_observation" not in code_only
    assert "trace_operation" not in code_only
    assert "get_langfuse_client" not in code_only


# ---------------------------------------------------------------------------
# Step 7C — Bounded batch fetcher
# ---------------------------------------------------------------------------

import asyncio

from app.modules.evidence_acquisition.batch import (
    DEFAULT_MAX_CONCURRENCY,
    ABSOLUTE_MAX_CONCURRENCY,
    fetch_evidence_batch,
)


# --- empty input ---

@pytest.mark.asyncio
async def test_batch_empty_input():
    result = await fetch_evidence_batch([])
    assert result.status == EvidenceAcquisitionStatus.COMPLETED
    assert result.evidence_items == []
    assert result.total_sources == 0
    assert result.successful_sources == 0
    assert result.failed_sources == 0


# --- storage wiring (G1) ---

@pytest.mark.asyncio
async def test_batch_threads_storage_service():
    """Batch acquisition persists each successful item to the shared storage."""
    from app.modules.evidence_intelligence.rag_indexing import (
        _generate_evidence_storage_key,
    )
    from app.services.storage.service import StorageService

    sources = [
        _make_selected_source(normalized_url="https://example.com/a"),
        _make_selected_source(normalized_url="https://example.com/b"),
    ]
    storage = StorageService()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=_make_fetched_source(),
    ):
        result = await fetch_evidence_batch(sources, storage_service=storage)

    assert result.successful_sources == 2
    for item in result.evidence_items:
        assert item.metadata["storage_key"]
        assert _generate_evidence_storage_key(item) == item.metadata["storage_key"]
        stored = await storage.get(item.metadata["storage_key"])
        assert stored.success
        assert stored.data == item.markdown.encode("utf-8")


@pytest.mark.asyncio
async def test_batch_failed_items_not_stored():
    """Batch acquisition never persists failed items."""
    from app.services.storage.service import StorageService

    sources = [
        _make_selected_source(normalized_url="https://example.com/good"),
        _make_selected_source(normalized_url="https://example.com/bad"),
    ]
    storage = StorageService()

    async def _mixed_fetch(url, **kwargs):
        if "bad" in url:
            raise RuntimeError(f"Fetch failed: {url}")
        return _make_fetched_source(url=url)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_mixed_fetch,
    ):
        result = await fetch_evidence_batch(sources, storage_service=storage)

    assert result.successful_sources == 1
    assert result.failed_sources == 1
    assert len(storage._memory.list_keys()) == 1
    stored_items = [
        item for item in result.evidence_items
        if "storage_key" in item.metadata
    ]
    assert len(stored_items) == 1
    assert stored_items[0].source_url == "https://example.com/good"
    assert stored_items[0].status == EvidenceItemStatus.SUCCESS


# --- single source ---

@pytest.mark.asyncio
async def test_batch_single_source():
    source = _make_selected_source()
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        result = await fetch_evidence_batch([source])

    assert result.status == EvidenceAcquisitionStatus.COMPLETED
    assert len(result.evidence_items) == 1
    assert result.total_sources == 1
    assert result.successful_sources == 1
    assert result.failed_sources == 0
    assert result.evidence_items[0].source_url == "https://example.com/product"
    assert result.evidence_items[0].status == EvidenceItemStatus.SUCCESS


# --- multiple sources ---

@pytest.mark.asyncio
async def test_batch_multiple_sources():
    sources = [
        _make_selected_source(
            normalized_url=f"https://example.com/page{i}",
            selection_rank=i,
        )
        for i in range(1, 4)
    ]
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        result = await fetch_evidence_batch(sources)

    assert result.status == EvidenceAcquisitionStatus.COMPLETED
    assert len(result.evidence_items) == 3
    assert result.total_sources == 3
    assert result.successful_sources == 3
    assert result.failed_sources == 0


# --- deterministic ordering ---

@pytest.mark.asyncio
async def test_batch_deterministic_ordering():
    """Output order matches input order regardless of completion order."""
    sources = [
        _make_selected_source(
            normalized_url=f"https://example.com/page{i}",
            title=f"Page {i}",
            selection_rank=i,
        )
        for i in range(1, 5)
    ]

    # Make fetches complete in reverse order by adding delays
    call_order = []

    async def _slow_fetch(source, **kwargs):
        # page4 finishes first, page1 finishes last
        delay = float(source.selection_rank) * 0.05
        await asyncio.sleep(delay)
        call_order.append(source.normalized_url)
        return _make_fetched_source(
            url=source.normalized_url,
            title=source.title,
        )

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_slow_fetch,
    ):
        result = await fetch_evidence_batch(sources, max_concurrency=4)

    # Output must be in input order, not completion order
    assert result.evidence_items[0].source_url == "https://example.com/page1"
    assert result.evidence_items[1].source_url == "https://example.com/page2"
    assert result.evidence_items[2].source_url == "https://example.com/page3"
    assert result.evidence_items[3].source_url == "https://example.com/page4"


# --- max_concurrency configuration ---

@pytest.mark.asyncio
async def test_batch_max_concurrency_clamped_low():
    """max_concurrency < 1 is clamped to 1."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(3)]
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ) as mock_fetch:
        result = await fetch_evidence_batch(sources, max_concurrency=0)
        assert mock_fetch.call_count == 3
        assert result.total_sources == 3


@pytest.mark.asyncio
async def test_batch_max_concurrency_clamped_high():
    """max_concurrency > ABSOLUTE_MAX is clamped."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(3)]
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        result = await fetch_evidence_batch(sources, max_concurrency=100)
        assert result.total_sources == 3
        assert result.status == EvidenceAcquisitionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_respects_concurrency_limit():
    """At most max_concurrency fetches run concurrently."""
    sources = [_make_selected_source(normalized_url=f"https://example.com/p{i}") for i in range(6)]
    max_active = 0
    active_count = 0

    async def _tracking_fetch(source, **kwargs):
        nonlocal max_active, active_count
        active_count += 1
        if active_count > max_active:
            max_active = active_count
        await asyncio.sleep(0.02)
        active_count -= 1
        return _make_fetched_source(url=source.normalized_url)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_tracking_fetch,
    ):
        result = await fetch_evidence_batch(sources, max_concurrency=2)

    assert max_active <= 2
    assert result.total_sources == 6


# --- failure isolation ---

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
        return _make_fetched_source(url=url)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_selectively_fail,
    ):
        result = await fetch_evidence_batch(sources)

    assert result.status == EvidenceAcquisitionStatus.PARTIAL
    assert result.total_sources == 3
    assert result.successful_sources == 2
    assert result.failed_sources == 1

    # Check each item
    good1 = result.evidence_items[0]
    bad = result.evidence_items[1]
    good2 = result.evidence_items[2]

    assert good1.status == EvidenceItemStatus.SUCCESS
    assert bad.status == EvidenceItemStatus.FAILED
    assert bad.error == "Fetch failed for bad source"
    assert good2.status == EvidenceItemStatus.SUCCESS


@pytest.mark.asyncio
async def test_batch_multiple_failed():
    """Multiple source failures are each isolated."""
    sources = [
        _make_selected_source(normalized_url="https://example.com/bad1", selection_rank=1),
        _make_selected_source(normalized_url="https://example.com/good", selection_rank=2),
        _make_selected_source(normalized_url="https://example.com/bad2", selection_rank=3),
    ]

    async def _selectively_fail(url, **kwargs):
        if "bad" in url:
            raise RuntimeError(f"Failed: {url}")
        return _make_fetched_source(url=url)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_selectively_fail,
    ):
        result = await fetch_evidence_batch(sources)

    assert result.status == EvidenceAcquisitionStatus.PARTIAL
    assert result.total_sources == 3
    assert result.successful_sources == 1
    assert result.failed_sources == 2

    assert result.evidence_items[0].status == EvidenceItemStatus.FAILED
    assert result.evidence_items[1].status == EvidenceItemStatus.SUCCESS
    assert result.evidence_items[2].status == EvidenceItemStatus.FAILED


@pytest.mark.asyncio
async def test_batch_all_failed():
    """All sources failing produces FAILED status."""
    sources = [
        _make_selected_source(normalized_url="https://example.com/bad1"),
        _make_selected_source(normalized_url="https://example.com/bad2"),
    ]

    async def _always_fail(source, **kwargs):
        raise RuntimeError("Always fails")

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_always_fail,
    ):
        result = await fetch_evidence_batch(sources)

    assert result.status == EvidenceAcquisitionStatus.FAILED
    assert result.total_sources == 2
    assert result.successful_sources == 0
    assert result.failed_sources == 2
    assert all(item.status == EvidenceItemStatus.FAILED for item in result.evidence_items)


# --- provenance preservation ---

@pytest.mark.asyncio
async def test_batch_preserves_provenance():
    """Every result preserves source provenance."""
    source = _make_selected_source(
        selection_rank=7,
        selection_reason="high relevance",
        search_provenance={"query": "test", "priority": 2},
        metadata={"score": 0.9},
    )
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        result = await fetch_evidence_batch([source])

    item = result.evidence_items[0]
    assert item.selection_rank == 7
    assert item.selection_reason == "high relevance"
    assert item.search_provenance == {"query": "test", "priority": 2}
    assert item.metadata["score"] == 0.9
    assert item.metadata["original_url"] == "https://example.com/product?ref=123"


@pytest.mark.asyncio
async def test_batch_preserves_provenance_on_failure():
    """Failed evidence items also preserve source provenance."""
    source = _make_selected_source(
        selection_rank=3,
        selection_reason="test reason",
        search_provenance={"query": "q"},
    )

    async def _fail(source, **kwargs):
        raise ConnectionError("Network issue")

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_fail,
    ):
        result = await fetch_evidence_batch([source])

    item = result.evidence_items[0]
    assert item.status == EvidenceItemStatus.FAILED
    assert item.selection_rank == 3
    assert item.selection_reason == "test reason"
    assert item.search_provenance == {"query": "q"}
    assert item.metadata["original_url"] == "https://example.com/product?ref=123"


# --- aggregate counts ---

@pytest.mark.asyncio
async def test_batch_aggregate_counts():
    """Aggregate counts are accurate."""
    sources = [
        _make_selected_source(normalized_url=f"https://example.com/p{i}")
        for i in range(5)
    ]

    call_count = 0

    async def _partial_fail(url, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count in (2, 4):
            raise RuntimeError("Fail")
        return _make_fetched_source(url=url)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_partial_fail,
    ):
        result = await fetch_evidence_batch(sources)

    assert result.total_sources == 5
    assert result.successful_sources == 3
    assert result.failed_sources == 2


# --- status determination ---

@pytest.mark.asyncio
async def test_batch_status_completed():
    sources = [_make_selected_source()]
    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=_make_fetched_source(),
    ):
        result = await fetch_evidence_batch(sources)
    assert result.status == EvidenceAcquisitionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_status_partial():
    sources = [
        _make_selected_source(normalized_url="https://example.com/good"),
        _make_selected_source(normalized_url="https://example.com/bad"),
    ]

    async def _fail(url, **kwargs):
        if "bad" in url:
            raise RuntimeError("Fail")
        return _make_fetched_source(url=url)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_fail,
    ):
        result = await fetch_evidence_batch(sources)
    assert result.status == EvidenceAcquisitionStatus.PARTIAL


@pytest.mark.asyncio
async def test_batch_status_failed():
    sources = [_make_selected_source()]

    async def _fail(source, **kwargs):
        raise RuntimeError("Fail")

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_fail,
    ):
        result = await fetch_evidence_batch(sources)
    assert result.status == EvidenceAcquisitionStatus.FAILED


# --- reuse of fetch_evidence ---

@pytest.mark.asyncio
async def test_batch_reuses_fetch_evidence():
    """Batch calls fetch_evidence, not fetch_source directly."""
    source = _make_selected_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=_make_fetched_source(),
    ) as mock_direct:
        with patch(
            "app.modules.evidence_acquisition.batch.fetch_evidence",
            new_callable=AsyncMock,
            return_value=EvidenceItem(
                source_url="https://example.com/product",
                source_type="official",
            ),
        ) as mock_batch_fn:
            result = await fetch_evidence_batch([source])

            # fetch_evidence was called (via batch), not fetch_source directly
            mock_batch_fn.assert_called_once()
            mock_direct.assert_not_called()
            assert len(result.evidence_items) == 1


# --- no duplicate retries ---

@pytest.mark.asyncio
async def test_batch_no_duplicate_retry():
    """Each source is fetched exactly once."""
    sources = [
        _make_selected_source(normalized_url=f"https://example.com/p{i}")
        for i in range(3)
    ]

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=_make_fetched_source(),
    ) as mock_fetch:
        await fetch_evidence_batch(sources)
        assert mock_fetch.call_count == 3


# --- no duplicate Langfuse ---

@pytest.mark.asyncio
async def test_batch_no_duplicate_langfuse():
    """Batch does not create Langfuse observations."""
    import app.modules.evidence_acquisition.batch as mod
    import inspect

    source = inspect.getsource(mod)
    code_lines = [
        line for line in source.split("\n")
        if line.strip()
        and not line.strip().startswith("#")
        and not line.strip().startswith('"""')
        and not line.strip().startswith("'")
    ]
    code_only = "\n".join(code_lines)
    assert "from app.services.observability" not in code_only
    assert "start_observation" not in code_only
    assert "trace_operation" not in code_only
    assert "get_langfuse_client" not in code_only


# --- no LLM usage ---

@pytest.mark.asyncio
async def test_batch_no_llm_call():
    """Batch does not call LLMs."""
    import app.modules.evidence_acquisition.batch as mod
    import inspect

    source_code = inspect.getsource(mod)
    code_lines = [
        line for line in source_code.split("\n")
        if line.strip()
        and not line.strip().startswith("#")
        and not line.strip().startswith('"""')
        and not line.strip().startswith("'")
    ]
    code_only = "\n".join(code_lines)
    assert "ollama" not in code_only.lower()
    assert "llm" not in code_only.lower()
    assert "chat" not in code_only.lower()


# --- JSON/checkpoint-safe output ---

@pytest.mark.asyncio
async def test_batch_output_is_json_serializable():
    """Result and all evidence items are JSON-serializable."""
    sources = [
        _make_selected_source(
            normalized_url=f"https://example.com/p{i}",
            search_provenance={"query": f"q{i}"},
        )
        for i in range(2)
    ]

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=_make_fetched_source(),
    ):
        result = await fetch_evidence_batch(sources)

    # Result serializes
    result_json = json.dumps(result.model_dump())
    deserialized = json.loads(result_json)
    assert deserialized["total_sources"] == 2

    # Each evidence item serializes
    for item in result.evidence_items:
        item_json = json.dumps(item.model_dump())
        assert json.loads(item_json)["source_url"] == item.source_url


# --- deterministic behavior ---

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
    mock_fetched = _make_fetched_source()

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        new_callable=AsyncMock,
        return_value=mock_fetched,
    ):
        r1 = await fetch_evidence_batch(sources)
        r2 = await fetch_evidence_batch(sources)

    assert r1.status == r2.status
    assert r1.total_sources == r2.total_sources
    assert r1.successful_sources == r2.successful_sources
    for i1, i2 in zip(r1.evidence_items, r2.evidence_items):
        assert i1.source_url == i2.source_url
        assert i1.status == i2.status
        assert i1.selection_rank == i2.selection_rank


# --- slow first source ordering ---

@pytest.mark.asyncio
async def test_batch_slow_first_source_preserves_order():
    """When the first source is slow, output still matches input order."""
    sources = [
        _make_selected_source(normalized_url="https://example.com/slow"),
        _make_selected_source(normalized_url="https://example.com/fast"),
    ]

    async def _delayed_fetch(source, **kwargs):
        if "slow" in source.normalized_url:
            await asyncio.sleep(0.1)
        return _make_fetched_source(url=source.normalized_url)

    with patch(
        "app.modules.evidence_acquisition.fetcher.fetch_source",
        side_effect=_delayed_fetch,
    ):
        result = await fetch_evidence_batch(sources, max_concurrency=2)

    assert result.evidence_items[0].source_url == "https://example.com/slow"
    assert result.evidence_items[1].source_url == "https://example.com/fast"
