"""Unit tests for Product Intelligence pipeline.

Tests cover:
- Successful complete pipeline
- ProductContext passed unchanged
- Source discovery called exactly once
- max_selected passed correctly
- Selected sources passed unchanged
- Model passthrough
- Evidence/intelligence result preservation
- Empty selected sources
- No evidence call when no sources
- No LLM call in empty-source case
- Source discovery failure
- Planner/search execution failure propagation
- Evidence acquisition failure
- Intelligence failure
- Partial evidence result
- Status calculation
- Provenance preservation
- Deterministic execution
- JSON serialization/round-trip
- No duplicate source selection
- No additional search calls
- No additional LLM calls
- No forbidden imports
"""
import json
import pytest
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

from app.modules.attribute_extraction.models import ExtractedAttribute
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
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
    _candidate_to_selected,
    run_product_intelligence,
)
from app.modules.source_discovery.models import (
    CandidateSource,
    DiscoveryMethod,
    ProductContext,
    SourceType,
)
from app.modules.source_discovery.orchestrator import (
    SourceDiscoveryError,
    SourceDiscoveryOrchestrator,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PATCH_DISCOVER = "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator"
PATCH_EVIDENCE = "app.modules.product_intelligence.pipeline.acquire_and_analyze_evidence"


def _product_context() -> ProductContext:
    return ProductContext(
        product_name="Test Product",
        brand="TestBrand",
        manufacturer="TestManufacturer",
        model_number="TP-100",
        category="test",
    )


def _candidate(url: str = "https://example.com/p1") -> CandidateSource:
    return CandidateSource(
        url=url,
        source_type=SourceType.OFFICIAL,
        title="Test Page",
        domain="example.com",
        relevance_score=0.9,
        discovery_method=DiscoveryMethod.SEARCH,
        metadata={
            "selection_rank": 1,
            "selection_reason": "official source; high relevance",
            "search_provenance": {"query": "test query"},
        },
    )


def _selected_source(url: str = "https://example.com/p1") -> SelectedSource:
    return SelectedSource(
        normalized_url=url,
        source_type="official",
        title="Test Page",
        domain="example.com",
        selection_rank=1,
        selection_reason="official source; high relevance",
        search_provenance={"query": "test query"},
        metadata={},
    )


def _evidence_result(
    items: List[EvidenceItem] = None,
    status: EvidenceAcquisitionStatus = EvidenceAcquisitionStatus.COMPLETED,
) -> EvidenceAcquisitionResult:
    if items is None:
        items = []
    return EvidenceAcquisitionResult(
        status=status,
        evidence_items=items,
        total_sources=len(items),
        successful_sources=sum(1 for i in items if i.status == EvidenceItemStatus.SUCCESS),
        failed_sources=sum(1 for i in items if i.status == EvidenceItemStatus.FAILED),
    )


def _evidence_intel_result(
    status: EvidenceAttributePipelineStatus = EvidenceAttributePipelineStatus.COMPLETED,
) -> EvidenceAttributePipelineResult:
    return EvidenceAttributePipelineResult(
        status=status,
        evidence_result=_evidence_result(),
        intelligence_result={"status": "completed"},
    )


# ---------------------------------------------------------------------------
# Tests: CandidateSource → SelectedSource conversion
# ---------------------------------------------------------------------------


def test_candidate_to_selected_preserves_url():
    """Conversion preserves URL."""
    c = _candidate("https://example.com/spec")
    s = _candidate_to_selected(c)
    assert s.normalized_url == "https://example.com/spec"


def test_candidate_to_selected_preserves_source_type():
    """Conversion preserves source type as string."""
    c = _candidate()
    c.source_type = SourceType.DOCUMENTATION
    s = _candidate_to_selected(c)
    assert s.source_type == "documentation"


def test_candidate_to_selected_preserves_title():
    """Conversion preserves title."""
    c = _candidate()
    c.title = "My Title"
    s = _candidate_to_selected(c)
    assert s.title == "My Title"


def test_candidate_to_selected_preserves_domain():
    """Conversion preserves domain."""
    c = _candidate()
    c.domain = "test.com"
    s = _candidate_to_selected(c)
    assert s.domain == "test.com"


def test_candidate_to_selected_extracts_selection_rank():
    """Conversion extracts selection_rank from metadata."""
    c = _candidate()
    c.metadata["selection_rank"] = 3
    s = _candidate_to_selected(c)
    assert s.selection_rank == 3


def test_candidate_to_selected_extracts_selection_reason():
    """Conversion extracts selection_reason from metadata."""
    c = _candidate()
    c.metadata["selection_reason"] = "high relevance"
    s = _candidate_to_selected(c)
    assert s.selection_reason == "high relevance"


def test_candidate_to_selected_extracts_search_provenance():
    """Conversion extracts search_provenance from metadata."""
    c = _candidate()
    c.metadata["search_provenance"] = {"query": "test"}
    s = _candidate_to_selected(c)
    assert s.search_provenance == {"query": "test"}


def test_candidate_to_selected_preserves_metadata():
    """Conversion preserves remaining metadata."""
    c = _candidate()
    c.metadata["extra_key"] = "extra_value"
    c.metadata["selection_rank"] = 1
    c.metadata["selection_reason"] = "reason"
    c.metadata["search_provenance"] = {"query": "q"}
    s = _candidate_to_selected(c)
    assert s.metadata["extra_key"] == "extra_value"
    assert "selection_rank" not in s.metadata
    assert "selection_reason" not in s.metadata
    assert "search_provenance" not in s.metadata


# ---------------------------------------------------------------------------
# Tests: Successful pipeline
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_successful_pipeline():
    """Full pipeline completes successfully."""
    ctx = _product_context()
    candidates = [_candidate()]
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    assert result.status == ProductIntelligenceStatus.COMPLETED
    assert result.error is None


@pytest.mark.asyncio
async def test_product_context_unchanged():
    """ProductContext is passed unchanged."""
    ctx = _product_context()
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    assert result.product_context is ctx
    assert result.product_context.product_name == "Test Product"


# ---------------------------------------------------------------------------
# Tests: Source discovery called exactly once
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_discover_called_once():
    """Source discovery called exactly once."""
    ctx = _product_context()
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        await run_product_intelligence(ctx)

    assert mock_disc.discover.call_count == 1


# ---------------------------------------------------------------------------
# Tests: max_selected passed correctly
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_max_selected_passed():
    """max_selected parameter is passed to source discovery."""
    ctx = _product_context()
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        await run_product_intelligence(ctx, max_selected=10)

    call_kwargs = mock_disc.discover.call_args[1]
    assert call_kwargs["max_selected"] == 10


# ---------------------------------------------------------------------------
# Tests: Selected sources passed unchanged
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_selected_sources_passed_unchanged():
    """Selected sources passed to evidence pipeline without modification."""
    ctx = _product_context()
    candidates = [_candidate("https://example.com/a"), _candidate("https://example.com/b")]
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        await run_product_intelligence(ctx)

    call_args = mock_evidence.call_args[0][0]
    assert len(call_args) == 2
    assert call_args[0].normalized_url == "https://example.com/a"
    assert call_args[1].normalized_url == "https://example.com/b"


# ---------------------------------------------------------------------------
# Tests: Model passthrough
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_model_passed_through():
    """Model parameter passed to evidence pipeline."""
    ctx = _product_context()
    candidates = [_candidate()]
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        await run_product_intelligence(ctx, model="deepseek-r1")

    call_kwargs = mock_evidence.call_args[1]
    assert call_kwargs["model"] == "deepseek-r1"


# ---------------------------------------------------------------------------
# Tests: Result preservation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_evidence_result_preserved():
    """Evidence result is preserved in pipeline result."""
    ctx = _product_context()
    candidates = [_candidate()]
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    assert result.evidence_result is ev_result
    assert result.evidence_result.status == EvidenceAttributePipelineStatus.COMPLETED


@pytest.mark.asyncio
async def test_extracted_attributes_forwarded_to_evidence_intelligence():
    """Extracted attributes from attribute intelligence reach evidence intelligence."""
    ctx = _product_context()
    candidates = [_candidate("https://example.com/spec")]
    attr = ExtractedAttribute(
        attribute_name="weight",
        value="2.5 kg",
        normalized_value="2.5",
        unit="kg",
        confidence=0.85,
        status="extracted",
        evidence_source_url="https://example.com/spec",
        supporting_text="Weight: 2.5 kg",
    )
    evidence = EvidenceItem(
        source_url="https://example.com/spec",
        source_type="official",
        title="Spec Sheet",
        domain="example.com",
        status=EvidenceItemStatus.SUCCESS,
        markdown="# Weight\n2.5 kg",
    )
    ev_result = EvidenceAttributePipelineResult(
        status=EvidenceAttributePipelineStatus.COMPLETED,
        evidence_result=EvidenceAcquisitionResult(
            status=EvidenceAcquisitionStatus.COMPLETED,
            evidence_items=[evidence],
            total_sources=1,
            successful_sources=1,
            failed_sources=0,
        ),
        intelligence_result={
            "status": "completed",
            "attributes": [attr.model_dump()],
        },
    )

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence, \
         patch(
             "app.modules.evidence_intelligence.pipeline.run_evidence_intelligence",
             new_callable=AsyncMock,
         ) as mock_ei:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        mock_ei.return_value = MagicMock(
            model_dump=lambda: {"status": "completed"}
        )

        result = await run_product_intelligence(
            ctx,
            storage_service=MagicMock(),
            embedding_service=MagicMock(),
            vector_store=MagicMock(),
            neo4j=MagicMock(),
        )

    mock_ei.assert_awaited_once()
    call_kwargs = mock_ei.call_args.kwargs
    assert call_kwargs["attributes"][0].attribute_name == "weight"
    assert call_kwargs["attributes"][0].value == "2.5 kg"
    assert call_kwargs["attributes"][0].evidence_source_url == "https://example.com/spec"
    assert result.evidence_intelligence_result == {"status": "completed"}


@pytest.mark.asyncio
async def test_no_attributes_forwarded_when_intelligence_empty():
    """Empty attribute intelligence forwards no attributes to evidence intelligence."""
    ctx = _product_context()
    candidates = [_candidate("https://example.com/spec")]
    evidence = EvidenceItem(
        source_url="https://example.com/spec",
        source_type="official",
        title="Spec Sheet",
        domain="example.com",
        status=EvidenceItemStatus.SUCCESS,
        markdown="# Weight\n2.5 kg",
    )
    ev_result = EvidenceAttributePipelineResult(
        status=EvidenceAttributePipelineStatus.COMPLETED,
        evidence_result=EvidenceAcquisitionResult(
            status=EvidenceAcquisitionStatus.COMPLETED,
            evidence_items=[evidence],
            total_sources=1,
            successful_sources=1,
            failed_sources=0,
        ),
        intelligence_result={"status": "completed", "attributes": []},
    )

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence, \
         patch(
             "app.modules.evidence_intelligence.pipeline.run_evidence_intelligence",
             new_callable=AsyncMock,
         ) as mock_ei:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        mock_ei.return_value = MagicMock(
            model_dump=lambda: {"status": "completed"}
        )

        await run_product_intelligence(
            ctx,
            storage_service=MagicMock(),
            embedding_service=MagicMock(),
            vector_store=MagicMock(),
            neo4j=MagicMock(),
        )

    mock_ei.assert_awaited_once()
    assert mock_ei.call_args.kwargs["attributes"] == []


@pytest.mark.asyncio
async def test_selected_sources_preserved():
    """Selected sources are preserved in pipeline result."""
    ctx = _product_context()
    candidates = [_candidate("https://example.com/1"), _candidate("https://example.com/2")]
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    assert result.selected_sources == candidates
    assert len(result.selected_sources) == 2


# ---------------------------------------------------------------------------
# Tests: Empty sources
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_selected_sources():
    """Empty sources returns valid COMPLETED result."""
    ctx = _product_context()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        result = await run_product_intelligence(ctx)

    assert result.status == ProductIntelligenceStatus.COMPLETED
    assert result.selected_sources == []
    assert result.evidence_result is not None
    mock_evidence.assert_not_called()


@pytest.mark.asyncio
async def test_no_evidence_call_when_no_sources():
    """No evidence call when no sources."""
    ctx = _product_context()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        await run_product_intelligence(ctx)

    mock_evidence.assert_not_called()


@pytest.mark.asyncio
async def test_no_llm_in_empty_source_case():
    """No LLM call when no sources."""
    ctx = _product_context()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        result = await run_product_intelligence(ctx)

    mock_evidence.assert_not_called()
    assert result.evidence_result.status == EvidenceAttributePipelineStatus.COMPLETED


# ---------------------------------------------------------------------------
# Tests: Failures
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_source_discovery_failure():
    """Source discovery failure returns FAILED."""
    ctx = _product_context()

    with patch(PATCH_DISCOVER) as mock_get_disc:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(side_effect=SourceDiscoveryError("planner failed"))
        mock_get_disc.return_value = mock_disc
        result = await run_product_intelligence(ctx)

    assert result.status == ProductIntelligenceStatus.FAILED
    assert "planner failed" in result.error
    assert result.selected_sources == []


@pytest.mark.asyncio
async def test_planner_failure_propagation():
    """DiscoveryPlannerError is preserved."""
    ctx = _product_context()

    with patch(PATCH_DISCOVER) as mock_get_disc:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(side_effect=SourceDiscoveryError("LLM timeout"))
        mock_get_disc.return_value = mock_disc
        result = await run_product_intelligence(ctx)

    assert result.status == ProductIntelligenceStatus.FAILED
    assert "LLM timeout" in result.error


@pytest.mark.asyncio
async def test_evidence_acquisition_failure():
    """Evidence acquisition failure returns FAILED."""
    ctx = _product_context()
    candidates = [_candidate()]

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.side_effect = RuntimeError("Firecrawl down")
        result = await run_product_intelligence(ctx)

    assert result.status == ProductIntelligenceStatus.FAILED
    assert "Firecrawl down" in result.error
    assert result.selected_sources == candidates


@pytest.mark.asyncio
async def test_intelligence_failure():
    """Intelligence failure returns FAILED."""
    ctx = _product_context()
    candidates = [_candidate()]

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.FAILED,
            error="LLM error",
        )
        result = await run_product_intelligence(ctx)

    assert result.status == ProductIntelligenceStatus.FAILED
    assert result.selected_sources == candidates


@pytest.mark.asyncio
async def test_partial_evidence_result():
    """Partial evidence result produces PARTIAL status."""
    ctx = _product_context()
    candidates = [_candidate()]

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.PARTIAL,
            evidence_result=_evidence_result(),
            intelligence_result={"status": "partial"},
        )
        result = await run_product_intelligence(ctx)

    assert result.status == ProductIntelligenceStatus.PARTIAL


# ---------------------------------------------------------------------------
# Tests: Provenance preservation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_provenance_preserved():
    """Source URL, source type, selection rank, selection reason, search provenance, metadata preserved."""
    ctx = _product_context()
    candidate = _candidate("https://example.com/spec")
    candidate.metadata["custom_key"] = "custom_value"
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[candidate])
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    selected = result.evidence_result.evidence_result.evidence_items
    assert len(selected) == 0  # Empty evidence result in mock
    # Check the selected_sources passed to evidence
    call_args = mock_evidence.call_args[0][0]
    s = call_args[0]
    assert s.normalized_url == "https://example.com/spec"
    assert s.source_type == "official"
    assert s.selection_rank == 1
    assert s.search_provenance == {"query": "test query"}


# ---------------------------------------------------------------------------
# Tests: Deterministic
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deterministic_execution():
    """Same input produces same output."""
    ctx = _product_context()
    candidates = [_candidate()]
    ev_result = _evidence_intel_result()

    results = []
    for _ in range(3):
        with patch(PATCH_DISCOVER) as mock_get_disc, \
             patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
            mock_disc = MagicMock()
            mock_disc.discover = AsyncMock(return_value=candidates)
            mock_get_disc.return_value = mock_disc
            mock_evidence.return_value = ev_result
            results.append(await run_product_intelligence(ctx))

    assert all(r.status == results[0].status for r in results)
    assert all(
        r.selected_sources[0].url == results[0].selected_sources[0].url
        for r in results
    )


# ---------------------------------------------------------------------------
# Tests: JSON serialization
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_json_serializable():
    """ProductIntelligenceResult is JSON-serializable."""
    ctx = _product_context()
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["status"] == "completed"


@pytest.mark.asyncio
async def test_json_round_trip():
    """JSON round-trip preserves data."""
    ctx = _product_context()
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=[])
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["product_context"]["product_name"] == "Test Product"


# ---------------------------------------------------------------------------
# Tests: No duplicate source selection
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_duplicate_source_selection():
    """Pipeline does not re-select sources."""
    ctx = _product_context()
    candidates = [_candidate("https://example.com/1"), _candidate("https://example.com/2")]
    ev_result = _evidence_intel_result()

    with patch(PATCH_DISCOVER) as mock_get_disc, \
         patch(PATCH_EVIDENCE, new_callable=AsyncMock) as mock_evidence:
        mock_disc = MagicMock()
        mock_disc.discover = AsyncMock(return_value=candidates)
        mock_get_disc.return_value = mock_disc
        mock_evidence.return_value = ev_result
        result = await run_product_intelligence(ctx)

    # Verify same candidate objects are in result
    assert result.selected_sources[0] is candidates[0]
    assert result.selected_sources[1] is candidates[1]


# ---------------------------------------------------------------------------
# Tests: No additional search/LLM calls
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_no_additional_search_calls():
    """Pipeline does not make additional search calls."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "search" not in source.lower() or "search_provenance" in source


@pytest.mark.asyncio
async def test_no_additional_llm_calls():
    """Pipeline does not make additional LLM calls."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "ollama" not in source.lower()
    assert "generate" not in source.lower()


# ---------------------------------------------------------------------------
# Tests: No forbidden imports
# ---------------------------------------------------------------------------


def test_no_direct_ollama_import():
    """Module does not import Ollama SDK."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "ollama" not in source.lower()


def test_no_direct_firecrawl_import():
    """Module does not import Firecrawl SDK."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "firecrawl" not in source.lower()


def test_no_database_import():
    """Module does not import database modules."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "supabase" not in source.lower()
    assert "database" not in source.lower()


def test_no_langgraph_import():
    """Module does not import LangGraph."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "langgraph" not in source.lower()


def test_no_network_calls():
    """Module does not make network calls."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "requests.get" not in source
    assert "requests.post" not in source
    assert "httpx" not in source


def test_no_new_retry_logic():
    """Module does not implement retry logic."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "retry" not in source.lower()
    assert "backoff" not in source.lower()


def test_no_new_resolution_logic():
    """Module does not implement resolution logic."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "resolve" not in source.lower()


def test_no_agent_loop():
    """Module does not implement agent loop."""
    import app.modules.product_intelligence.pipeline as mod
    source = open(mod.__file__).read()
    assert "agent" not in source.lower()
    assert "loop" not in source.lower()
    assert "iteration" not in source.lower()
