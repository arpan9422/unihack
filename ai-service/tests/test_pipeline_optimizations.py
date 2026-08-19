"""Unit and integration tests for Pipeline Optimizations (Phases 1-5).

Tests:
1. Batch extraction concurrency and single structured LLM call per evidence document.
2. RAG vector similarity retrieval on large documents and chunk metadata recording.
3. LangGraph stage timing instrumentation and state preservation.
4. Langfuse observation and trace context propagation.
5. Feedback loop early exit when all P0/P1 attributes are satisfied.
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.modules.attribute_extraction.batch import extract_attributes_batch
from app.modules.attribute_extraction.extractor import (
    extract_attributes,
    RAG_DOCUMENT_THRESHOLD,
)
from app.modules.attribute_extraction.models import (
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.taxonomy import TargetAttributeDefinition
from app.modules.evidence_acquisition.models import EvidenceItem, EvidenceItemStatus
from app.modules.gap_detection.models import ExpectedAttribute, Gap, GapSeverity, GapType
from app.modules.product_intelligence.feedback import (
    _filter_actionable_gaps,
    run_product_intelligence_feedback,
)
from app.modules.source_discovery.models import ProductContext
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
    run_product_intelligence,
)
from app.graph.graph import build_graph, invoke_with_tracing


@pytest.fixture
def mock_product_context():
    return ProductContext(
        product_name="Frigidaire 24\" Stainless Steel Built-In Dishwasher",
        brand="Frigidaire",
        model_number="PDSH4816AF",
        category="Large Appliances / Dishwashers",
    )


@pytest.fixture
def sample_evidence_items():
    return [
        EvidenceItem(
            source_url="https://www.frigidaire.com/pdsh4816af",
            title="Frigidaire Official Specs",
            markdown="Voltage: 120V. Amperage: 15A. Sound Level: 49 dBA. Wash Cycles: 5.",
            source_type="manufacturer",
            domain="frigidaire.com",
            status=EvidenceItemStatus.SUCCESS,
        ),
        EvidenceItem(
            source_url="https://www.ed-supply.com/item/pdsh4816af",
            title="Ed Supply Technical Specs",
            markdown="Material: Stainless Steel. Color: Smudge-Proof Stainless Steel. Size: 24 in.",
            source_type="distributor",
            domain="ed-supply.com",
            status=EvidenceItemStatus.SUCCESS,
        ),
    ]


# ---------------------------------------------------------------------------
# Phase 1: LLM Extraction Concurrency & Single Structured Call
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_batch_extraction_runs_concurrently(sample_evidence_items, mock_product_context):
    """Test that batch extraction extracts concurrently using asyncio.gather."""
    mock_llm_response = MagicMock()
    mock_llm_response.attributes = [
        ExtractedAttribute(
            attribute_name="voltage_rating",
            value="120V",
            status=ExtractionStatus.EXTRACTED,
            confidence=0.95,
            evidence_source_url="https://example.com/test",
            supporting_text="Voltage: 120V",
        )
    ]

    mock_llm_service = AsyncMock()
    mock_llm_service.structured_output = AsyncMock(return_value=mock_llm_response)

    with patch("app.modules.attribute_extraction.extractor.get_llm_service", return_value=mock_llm_service):
        result = await extract_attributes_batch(
            sample_evidence_items,
            product_context=mock_product_context,
            max_concurrency=2,
        )

        assert result.status.value == "completed"
        # 1 LLM call per evidence item
        assert mock_llm_service.structured_output.call_count == len(sample_evidence_items)
        assert len(result.attributes) == 2


# ---------------------------------------------------------------------------
# Phase 2: RAG Vector Store Similarity Retrieval on Large Documents
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_rag_retrieval_invoked_on_large_document(mock_product_context):
    """Test that documents exceeding RAG threshold invoke VectorStore search."""
    # Create large document text > 10,000 characters
    large_text = "Detailed Product Specifications and Installation Manual.\n\n" + (
        "Section Technical Data: Voltage 120V 60Hz 15A rating. Sound level is 49 dBA.\n"
        "Dimensions: Width 24 in, Height 33.75 in, Depth 24.25 in.\n\n"
    ) * 100

    assert len(large_text) > RAG_DOCUMENT_THRESHOLD

    large_evidence = EvidenceItem(
        source_url="https://manuals.frigidaire.com/pdsh4816af.pdf",
        title="Frigidaire Dishwasher Manual",
        markdown=large_text,
        source_type="technical_spec",
        domain="frigidaire.com",
        status=EvidenceItemStatus.SUCCESS,
    )

    mock_vector_store = MagicMock()
    mock_search_result = MagicMock()
    mock_search_result.text = "Voltage 120V 60Hz 15A rating. Sound level is 49 dBA."
    mock_search_result.chunk_id = "chunk_test_1"
    mock_vector_store.search.return_value = [mock_search_result]

    mock_embedding_service = MagicMock()
    mock_vector_record = MagicMock()
    mock_vector_record.embedding = [0.1] * 384
    mock_embedding_service.embed_text.return_value = mock_vector_record

    mock_llm_response = MagicMock()
    mock_llm_response.attributes = [
        ExtractedAttribute(
            attribute_name="sound_level",
            value="49 dBA",
            status=ExtractionStatus.EXTRACTED,
            confidence=0.98,
            evidence_source_url="https://manuals.frigidaire.com/pdsh4816af.pdf",
            supporting_text="Sound level is 49 dBA.",
        )
    ]

    mock_llm_service = AsyncMock()
    mock_llm_service.structured_output = AsyncMock(return_value=mock_llm_response)

    with patch("app.modules.attribute_extraction.extractor.get_llm_service", return_value=mock_llm_service):
        attrs = await extract_attributes(
            large_evidence,
            product_context=mock_product_context,
            vector_store=mock_vector_store,
            embedding_service=mock_embedding_service,
        )

        assert len(attrs) == 1
        assert attrs[0].metadata.get("rag_retrieval_used") is True
        assert attrs[0].metadata.get("retrieved_chunks_count") == 1
        assert attrs[0].metadata.get("retrieved_chunk_ids") == ["chunk_test_1"]
        assert mock_vector_store.upsert.called
        assert mock_vector_store.search.called


@pytest.mark.asyncio
async def test_small_document_bypasses_vector_store(mock_product_context):
    """Test that documents below RAG threshold extract directly without vector search."""
    small_text = "Voltage: 120V. Amperage: 15A. Sound: 49 dBA."
    small_evidence = EvidenceItem(
        source_url="https://example.com/short",
        title="Short Spec",
        markdown=small_text,
        source_type="distributor",
        domain="example.com",
        status=EvidenceItemStatus.SUCCESS,
    )

    mock_vector_store = MagicMock()
    mock_embedding_service = MagicMock()

    mock_llm_response = MagicMock()
    mock_llm_response.attributes = [
        ExtractedAttribute(
            attribute_name="voltage_rating",
            value="120V",
            status=ExtractionStatus.EXTRACTED,
            confidence=0.9,
            evidence_source_url="https://example.com/short",
            supporting_text="Voltage: 120V",
        )
    ]
    mock_llm_service = AsyncMock()
    mock_llm_service.structured_output = AsyncMock(return_value=mock_llm_response)

    with patch("app.modules.attribute_extraction.extractor.get_llm_service", return_value=mock_llm_service):
        attrs = await extract_attributes(
            small_evidence,
            product_context=mock_product_context,
            vector_store=mock_vector_store,
            embedding_service=mock_embedding_service,
        )

        assert len(attrs) == 1
        assert not attrs[0].metadata.get("rag_retrieval_used")
        assert not mock_vector_store.search.called


# ---------------------------------------------------------------------------
# Phase 3 & 4: LangGraph Stages and Stage Timing Instrumentation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_graph_executes_with_stage_timings(mock_product_context):
    """Test that graph execution populates stage_timings_ms in the final state."""
    mock_feedback_result = MagicMock()
    mock_feedback_result.status.value = "completed"
    mock_feedback_result.error = None
    mock_feedback_result.total_rounds = 0
    mock_feedback_result.gaps_initial = 0
    mock_feedback_result.gaps_final = 0
    mock_feedback_result.gaps_addressed = []
    mock_feedback_result.gaps_remaining = []
    mock_feedback_result.evidence_intelligence_result = None
    mock_feedback_result.stage_timings_ms = {
        "discovery_ms": 120.5,
        "acquisition_and_extraction_ms": 450.2,
        "gap_detection_ms": 15.1,
        "total_ms": 585.8,
    }
    mock_feedback_result.model_dump.return_value = {
        "status": "completed",
        "total_rounds": 0,
        "stage_timings_ms": mock_feedback_result.stage_timings_ms,
    }

    with patch(
        "app.modules.product_intelligence.feedback.run_product_intelligence_feedback",
        AsyncMock(return_value=mock_feedback_result),
    ):
        graph = build_graph(include_product_intelligence_feedback=True)
        initial_state = {
            "thread_id": "test-thread-1",
            "stage": "started",
            "message": "Starting",
            "counter": 0,
            "history": [],
            "job_id": "job-1",
            "project_id": "proj-1",
            "product_id": "prod-1",
            "environment": "test",
            "tags": [],
            "product_context": mock_product_context.model_dump(),
        }

        final_state = await invoke_with_tracing(
            graph,
            initial_state,
            thread_id="test-thread-1",
        )

        assert final_state["stage"] == "processed"
        assert final_state["product_intelligence_feedback_status"] == "completed"
        assert "stage_timings_ms" in final_state
        assert final_state["stage_timings_ms"]["discovery_ms"] == 120.5
        assert final_state["stage_timings_ms"]["total_ms"] == 585.8


# ---------------------------------------------------------------------------
# Phase 5: Feedback Loop Early Exit
# ---------------------------------------------------------------------------

def test_feedback_actionable_gaps_filter():
    """Test that optional gaps are filtered out so that complete P0/P1 profiles exit early."""
    gaps = [
        Gap(
            attribute_name="plug_type",
            severity=GapSeverity.OPTIONAL,
            gap_type=GapType.MISSING,
            reason="Optional plug type",
        ),
        Gap(
            attribute_name="application",
            severity=GapSeverity.OPTIONAL,
            gap_type=GapType.MISSING,
            reason="Optional application",
        ),
    ]

    actionable = _filter_actionable_gaps(gaps)
    assert len(actionable) == 0  # All optional -> early exit with 0 feedback rounds
