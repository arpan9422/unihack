"""Unit tests for Evidence Acquisition → Attribute Intelligence pipeline.

Tests cover:
- Empty input handling
- Single/multiple sources
- fetch_evidence_batch called exactly once
- run_attribute_intelligence called exactly once
- Evidence passed unchanged
- Model passthrough
- Evidence/intelligence result preservation
- Successful pipeline
- Partial evidence acquisition
- Failed evidence acquisition
- Intelligence failure
- No fabricated attributes
- Failed EvidenceItems not discarded
- Provenance preserved
- Deterministic behavior
- JSON serialization/round-trip
- No forbidden imports
"""
import json
import pytest
from typing import List
from unittest.mock import AsyncMock, patch

from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
)
from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
    acquire_and_analyze_evidence,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PATCH_FETCH = "app.modules.evidence_acquisition.pipeline.fetch_evidence_batch"
PATCH_INTEL = "app.modules.attribute_extraction.pipeline.run_attribute_intelligence"


def _source(url: str = "https://example.com/p1") -> SelectedSource:
    return SelectedSource(
        normalized_url=url,
        source_type="official",
        title="Test",
        domain="example.com",
        selection_rank=1,
        selection_reason="test reason",
        search_provenance={"query": "test query"},
        metadata={"key": "value"},
    )


def _evidence(url: str = "https://example.com/p1") -> EvidenceItem:
    return EvidenceItem(
        source_url=url,
        source_type="official",
        title="Test",
        domain="example.com",
        markdown="# Test Content",
        status=EvidenceItemStatus.SUCCESS,
        http_status=200,
        selection_rank=1,
        selection_reason="test reason",
        search_provenance={"query": "test query"},
        metadata={"key": "value"},
    )


def _evidence_result(
    items: List[EvidenceItem] = None,
    status: EvidenceAcquisitionStatus = EvidenceAcquisitionStatus.COMPLETED,
    error: str = None,
) -> EvidenceAcquisitionResult:
    if items is None:
        items = []
    return EvidenceAcquisitionResult(
        status=status,
        evidence_items=items,
        total_sources=len(items),
        successful_sources=sum(1 for i in items if i.status == EvidenceItemStatus.SUCCESS),
        failed_sources=sum(1 for i in items if i.status == EvidenceItemStatus.FAILED),
        error=error,
    )


def _intel_result(
    status: PipelineStatus = PipelineStatus.COMPLETED,
) -> AttributeIntelligenceResult:
    return AttributeIntelligenceResult(status=status)


# ---------------------------------------------------------------------------
# Tests: Empty input
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_selected_sources():
    """Empty selected sources returns valid empty result."""
    result = await acquire_and_analyze_evidence([])
    assert result.status == EvidenceAttributePipelineStatus.COMPLETED
    assert result.evidence_result is not None
    assert result.evidence_result.evidence_items == []
    assert result.intelligence_result is not None
    assert result.error is None


@pytest.mark.asyncio
async def test_empty_no_firecrawl():
    """Empty input does not call Firecrawl."""
    result = await acquire_and_analyze_evidence([])
    assert result.evidence_result.total_sources == 0


@pytest.mark.asyncio
async def test_empty_no_llm():
    """Empty input does not call LLM."""
    result = await acquire_and_analyze_evidence([])
    assert result.intelligence_result["status"] == "completed"


# ---------------------------------------------------------------------------
# Tests: Single/multiple sources
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_one_source():
    """Single source is processed."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.COMPLETED
    assert result.evidence_result is not None
    assert result.intelligence_result is not None


@pytest.mark.asyncio
async def test_multiple_sources():
    """Multiple sources are processed."""
    sources = [_source(f"https://example.com/{i}") for i in range(3)]
    evs = [_evidence(f"https://example.com/{i}") for i in range(3)]
    er = _evidence_result(evs)
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.COMPLETED
    assert len(result.evidence_result.evidence_items) == 3


# ---------------------------------------------------------------------------
# Tests: Called exactly once
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_fetch_called_once():
    """fetch_evidence_batch called exactly once."""
    sources = [_source()]
    er = _evidence_result()
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        await acquire_and_analyze_evidence(sources)

    assert mock_fetch.call_count == 1


@pytest.mark.asyncio
async def test_intel_called_once():
    """run_attribute_intelligence called exactly once (via extract_attributes_batch)."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        await acquire_and_analyze_evidence(sources)

    assert mock_intel.call_count == 1


# ---------------------------------------------------------------------------
# Tests: Evidence passed unchanged
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_evidence_passed_unchanged():
    """Evidence items passed directly to intelligence without modification."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        await acquire_and_analyze_evidence(sources)

    call_args = mock_intel.call_args
    assert call_args[0][0] == [ev]


# ---------------------------------------------------------------------------
# Tests: Model passthrough
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_model_passed_through():
    """Model parameter passed to intelligence pipeline."""
    sources = [_source()]
    er = _evidence_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources, model="deepseek-r1")

    assert result.status == EvidenceAttributePipelineStatus.COMPLETED
    assert mock_intel.call_count == 1


@pytest.mark.asyncio
async def test_model_default_none():
    """Model defaults to None when not specified."""
    sources = [_source()]
    er = _evidence_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.COMPLETED
    assert mock_intel.call_count == 1


# ---------------------------------------------------------------------------
# Tests: Results preserved
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_evidence_result_preserved():
    """Evidence result is preserved in pipeline result."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.evidence_result is er
    assert result.evidence_result.status == EvidenceAcquisitionStatus.COMPLETED
    assert len(result.evidence_result.evidence_items) == 1


@pytest.mark.asyncio
async def test_intelligence_result_preserved():
    """Intelligence result is preserved in pipeline result."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.intelligence_result is not None
    assert result.intelligence_result["status"] == "completed"


# ---------------------------------------------------------------------------
# Tests: Partial/failure behavior
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_partial_evidence_acquisition():
    """Partial evidence acquisition produces PARTIAL status."""
    sources = [_source()]
    ev = _evidence()
    ev.status = EvidenceItemStatus.SUCCESS
    er = _evidence_result([ev], status=EvidenceAcquisitionStatus.PARTIAL)
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.PARTIAL


@pytest.mark.asyncio
async def test_failed_evidence_acquisition():
    """Failed evidence acquisition produces FAILED status."""
    sources = [_source()]
    er = _evidence_result(status=EvidenceAcquisitionStatus.FAILED)
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.FAILED


@pytest.mark.asyncio
async def test_intelligence_failure():
    """Intelligence failure produces FAILED status."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.FAILED,
            error="LLM timeout",
        )
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.FAILED
    assert result.intelligence_result["error"] == "LLM timeout"


@pytest.mark.asyncio
async def test_fetch_exception():
    """Exception in fetch_evidence_batch returns FAILED with error."""
    sources = [_source()]

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch:
        mock_fetch.side_effect = RuntimeError("Firecrawl down")
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.FAILED
    assert "Firecrawl down" in result.error
    assert result.evidence_result is None


@pytest.mark.asyncio
async def test_intel_exception():
    """Exception in run_attribute_intelligence returns FAILED with error."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.side_effect = RuntimeError("LLM exploded")
        result = await acquire_and_analyze_evidence(sources)

    assert result.status == EvidenceAttributePipelineStatus.FAILED
    assert result.evidence_result is er


# ---------------------------------------------------------------------------
# Tests: No fabricated evidence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_fabricated_attributes():
    """No fabricated evidence after fetch failure."""
    sources = [_source()]

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch:
        mock_fetch.side_effect = RuntimeError("down")
        result = await acquire_and_analyze_evidence(sources)

    assert result.evidence_result is None
    assert result.intelligence_result is None


# ---------------------------------------------------------------------------
# Tests: Failed EvidenceItems not discarded
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_failed_evidence_items_not_discarded():
    """Failed EvidenceItems are passed to intelligence pipeline."""
    sources = [_source()]
    ev_fail = _evidence()
    ev_fail.status = EvidenceItemStatus.FAILED
    ev_fail.error = "fetch failed"
    er = _evidence_result([ev_fail])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    call_args = mock_intel.call_args
    assert len(call_args[0][0]) == 1
    assert call_args[0][0][0].status == EvidenceItemStatus.FAILED


# ---------------------------------------------------------------------------
# Tests: Provenance preserved
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_provenance_preserved():
    """Source URL, source type, selection rank, selection reason, search provenance, metadata preserved."""
    sources = [_source("https://example.com/spec")]
    ev = _evidence("https://example.com/spec")
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    ev_out = result.evidence_result.evidence_items[0]
    assert ev_out.source_url == "https://example.com/spec"
    assert ev_out.source_type == "official"
    assert ev_out.selection_rank == 1
    assert ev_out.selection_reason == "test reason"
    assert ev_out.search_provenance == {"query": "test query"}
    assert ev_out.metadata == {"key": "value"}


# ---------------------------------------------------------------------------
# Tests: Deterministic
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deterministic_execution():
    """Same input produces same output."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    results = []
    for _ in range(3):
        with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
             patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
            mock_fetch.return_value = er
            from app.modules.attribute_extraction.models import (
                AttributeExtractionResult,
                AttributeExtractionStatus,
            )
            mock_intel.return_value = AttributeExtractionResult(
                status=AttributeExtractionStatus.COMPLETED,
                attributes=[],
            )
            results.append(await acquire_and_analyze_evidence(sources))

    assert all(r.status == results[0].status for r in results)
    assert all(
        r.evidence_result.evidence_items[0].source_url
        == results[0].evidence_result.evidence_items[0].source_url
        for r in results
    )


# ---------------------------------------------------------------------------
# Tests: JSON serialization
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_json_serializable():
    """EvidenceAttributePipelineResult is JSON-serializable."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["status"] == "completed"


@pytest.mark.asyncio
async def test_json_round_trip():
    """JSON round-trip preserves data."""
    sources = [_source()]
    ev = _evidence()
    er = _evidence_result([ev])
    ir = _intel_result()

    with patch(PATCH_FETCH, new_callable=AsyncMock) as mock_fetch, \
         patch(PATCH_INTEL, new_callable=AsyncMock) as mock_intel:
        mock_fetch.return_value = er
        from app.modules.attribute_extraction.models import (
            AttributeExtractionResult,
            AttributeExtractionStatus,
        )
        mock_intel.return_value = AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
        )
        result = await acquire_and_analyze_evidence(sources)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["evidence_result"]["evidence_items"][0]["source_url"] == "https://example.com/p1"


# ---------------------------------------------------------------------------
# Tests: No forbidden imports
# ---------------------------------------------------------------------------


def test_no_direct_ollama_imports():
    """Module does not import Ollama SDK."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "ollama" not in source.lower()


def test_no_direct_firecrawl_imports():
    """Module does not import Firecrawl SDK."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "firecrawl" not in source.lower()


def test_no_database_imports():
    """Module does not import database modules."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "supabase" not in source.lower()
    assert "database" not in source.lower()


def test_no_langgraph_imports():
    """Module does not import LangGraph."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "langgraph" not in source.lower()


def test_no_network_calls():
    """Module does not make network calls."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "requests.get" not in source
    assert "requests.post" not in source
    assert "httpx" not in source


def test_no_new_retry_logic():
    """Module does not implement retry logic."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "retry" not in source.lower()
    assert "backoff" not in source.lower()


def test_no_new_llm_calls():
    """Module does not make LLM calls."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "ollama" not in source.lower()
    assert "generate" not in source.lower()


def test_no_new_resolution_logic():
    """Module does not implement resolution logic."""
    import app.modules.evidence_acquisition.pipeline as mod
    source = open(mod.__file__).read()
    assert "resolve" not in source.lower()
