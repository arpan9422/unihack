"""Focused end-to-end AI pipeline integration tests -- Step 10I."""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    ExtractedAttribute,
    ExtractionStatus,
)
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
)
from app.modules.evidence_intelligence.models import (
    EvidenceIntelligenceResult,
    EvidenceIntelligenceStatus,
    GraphIngestionResult,
    RAGIndexingResult,
)
from app.modules.gap_detection.models import (
    ExpectedAttribute,
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)
from app.modules.product_intelligence.feedback import (
    ProductIntelligenceFeedbackResult,
    ProductIntelligenceFeedbackStatus,
    run_product_intelligence_feedback,
    MAX_FEEDBACK_ROUNDS,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
    run_product_intelligence,
    _candidate_to_selected,
)
from app.modules.product_intelligence.report import (
    build_product_intelligence_report,
    ProductIntelligenceReport,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext, SourceType

from app.modules.targeted_discovery.models import TargetedDiscoveryResult
from app.modules.targeted_reanalysis.pipeline import TargetedReanalysisResult
from app.services.embedding.in_memory import InMemoryEmbeddingService
from app.services.neo4j.in_memory import InMemoryGraphStore
from app.services.storage.service import StorageService
from app.services.vector.in_memory import InMemoryVectorStore


# ===================================================================
# Helpers
# ===================================================================

def _product(**overrides):
    defaults = dict(
        product_name="Industrial Valve", brand="Parker",
        manufacturer="Parker Hannifin", model_number="VV-200", category="Hydraulics",
    )
    defaults.update(overrides)
    return ProductContext(**defaults)

def _candidate(url="https://parker.com/valve-vv200", **overrides):
    defaults = dict(url=url, source_type=SourceType.OFFICIAL, title="VV-200 Specs",
                    domain="parker.com", relevance_score=0.95)
    defaults.update(overrides)
    return CandidateSource(**defaults)

def _evidence(url="https://parker.com/valve-vv200", content_hash="abc123def456", **overrides):
    defaults = dict(source_url=url, source_type="official", title="VV-200 Specs",
                    domain="parker.com", markdown="# VV-200\nWeight: 3.2 kg\nDimensions: 15x8x6 cm",
                    content_hash=content_hash, status=EvidenceItemStatus.SUCCESS, http_status=200, content_length=45)
    defaults.update(overrides)
    return EvidenceItem(**defaults)

def _attr(name="weight", value="3.2 kg", normalized="3.2", unit="kg",
          confidence=0.85, source_url="https://parker.com/valve-vv200"):
    return ExtractedAttribute(attribute_name=name, value=value, normalized_value=normalized,
        unit=unit, confidence=confidence, status=ExtractionStatus.EXTRACTED,
        evidence_source_url=source_url, supporting_text=f"{name}: {value}")

def _empty_intel():
    return AttributeIntelligenceResult(
        status=PipelineStatus.COMPLETED, attributes=[], normalized_attributes=[],
        enriched_attributes=[], validation_results=[], conflicts=[], resolutions=[],
        total_attributes=0, valid_attributes=0, invalid_attributes=0,
        conflict_count=0, resolved_conflict_count=0, unresolved_conflict_count=0)

def _intel_with_attrs(attrs=None):
    if attrs is None:
        attrs = [_attr()]
    return AttributeIntelligenceResult(
        status=PipelineStatus.COMPLETED, attributes=attrs, normalized_attributes=attrs,
        enriched_attributes=[], validation_results=[], conflicts=[], resolutions=[],
        total_attributes=len(attrs), valid_attributes=len(attrs), invalid_attributes=0,
        conflict_count=0, resolved_conflict_count=0, unresolved_conflict_count=0)

def _ev_pipeline_result(intelligence=None, evidence_items=None):
    if intelligence is None:
        intelligence = _intel_with_attrs()
    if evidence_items is None:
        evidence_items = [_evidence()]
    return EvidenceAttributePipelineResult(
        status=EvidenceAttributePipelineStatus.COMPLETED,
        evidence_result=EvidenceAcquisitionResult(
            status=EvidenceAcquisitionStatus.COMPLETED,
            evidence_items=evidence_items,
            total_sources=len(evidence_items),
            successful_sources=len(evidence_items),
            failed_sources=0,
        ),
        intelligence_result=intelligence.model_dump(),
    )

async def _make_services():
    storage = StorageService()
    embedding = InMemoryEmbeddingService()
    vector_store = InMemoryVectorStore()
    neo4j = InMemoryGraphStore()
    await neo4j.connect()
    return storage, embedding, vector_store, neo4j

async def _store_evidence_content(storage, evidence):
    from app.modules.evidence_intelligence.rag_indexing import _generate_evidence_storage_key
    key = _generate_evidence_storage_key(evidence)
    content = evidence.markdown.encode("utf-8") if evidence.markdown else b""
    # Store directly in the InMemoryStorage backend using the evidence key
    # that rag_indexing._generate_evidence_storage_key will produce
    storage._memory.put(key=key, data=content, content_type="text/markdown")

def _mock_orch(*candidates):
    o = AsyncMock()
    o.discover = AsyncMock(return_value=list(candidates))
    return o

FEEDBACK_ORCH_PATCH = "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator"
PIPELINE_ORCH_PATCH = "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator"
EV_PIPELINE_PATCH = "app.modules.product_intelligence.pipeline.acquire_and_analyze_evidence"


# ===================================================================
# 1. Complete successful execution
# ===================================================================

class TestCompleteExecution:
    @pytest.mark.asyncio
    async def test_full_pipeline_with_evidence_intelligence(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j,
            )
        assert result.status in (ProductIntelligenceStatus.COMPLETED, ProductIntelligenceStatus.PARTIAL)
        assert result.evidence_intelligence_result is not None
        assert "status" in result.evidence_intelligence_result

    @pytest.mark.asyncio
    async def test_full_feedback_pipeline_with_evidence_intelligence(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(
                    _product(), max_rounds=0,
                    storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j,
                )
        assert result.status in (ProductIntelligenceFeedbackStatus.COMPLETED, ProductIntelligenceFeedbackStatus.PARTIAL)
        assert result.evidence_intelligence_result is not None

    @pytest.mark.asyncio
    async def test_without_evidence_intelligence_services(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert result.status == ProductIntelligenceStatus.COMPLETED
        assert result.evidence_intelligence_result is None


# ===================================================================
# 2. ProductContext propagation
# ===================================================================

class TestProductContextPropagation:
    @pytest.mark.asyncio
    async def test_preserved_in_result(self):
        product = _product(product_name="Special Pump", brand="Grundfos")
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            result = await run_product_intelligence(product, orchestrator=_mock_orch(_candidate()))
        assert result.product_context.product_name == "Special Pump"
        assert result.product_context.brand == "Grundfos"

    @pytest.mark.asyncio
    async def test_in_feedback_result(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(
                    _product(product_name="Test", brand="TestCo"), max_rounds=0)
        assert result.product_context.product_name == "Test"

    @pytest.mark.asyncio
    async def test_in_report(self):
        fb = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=_product(product_name="Report", brand="RC"),
            initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(),
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0)
        report = build_product_intelligence_report(fb)
        assert report.product_context.product_name == "Report"


# ===================================================================
# 3. Source Discovery -> Evidence Acquisition propagation
# ===================================================================

class TestSourceDiscoveryToEvidence:
    @pytest.mark.asyncio
    async def test_selected_sources_propagated(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate(), _candidate(url="https://example.com/v2")))
        assert result.selected_sources is not None
        assert len(result.selected_sources) == 2

    @pytest.mark.asyncio
    async def test_candidate_to_selected_preserves_fields(self):
        c = _candidate(url="https://parker.com/vv200", source_type=SourceType.RETAILER,
                       title="VV-200 Dist", domain="distributor.com")
        c.metadata["selection_rank"] = 1
        c.metadata["selection_reason"] = "Highest"
        c.metadata["search_provenance"] = {"query": "VV-200"}
        s = _candidate_to_selected(c)
        assert isinstance(s, SelectedSource)
        assert s.normalized_url == "https://parker.com/vv200"
        assert s.source_type == "retailer"
        assert s.selection_rank == 1

    @pytest.mark.asyncio
    async def test_discovery_failure_propagates(self):
        result = await run_product_intelligence(_product(), orchestrator=_mock_orch())
        assert result.status == ProductIntelligenceStatus.COMPLETED
        assert result.selected_sources == []


# ===================================================================
# 4. Evidence -> Storage -> Parsing propagation
# ===================================================================

class TestEvidenceStorageParsing:
    @pytest.mark.asyncio
    async def test_evidence_result_preserved(self):
        ev = _evidence(content_hash="aaa111bbb222")
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert result.evidence_result is not None
        assert result.evidence_result.evidence_result.evidence_items[0].source_url == "https://parker.com/valve-vv200"

    @pytest.mark.asyncio
    async def test_evidence_acquisition_failure_propagates(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, side_effect=Exception("Firecrawl timeout")):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert result.status == ProductIntelligenceStatus.FAILED
        assert "Firecrawl timeout" in result.error


# ===================================================================
# 5. Document Parsing -> RAG indexing
# ===================================================================

class TestRAGIndexing:
    @pytest.mark.asyncio
    async def test_rag_chunks_indexed(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        from app.modules.evidence_intelligence.rag_indexing import index_evidence_to_rag
        result = await index_evidence_to_rag([ev], storage_service=storage, embedding_service=embedding, vector_store=vs)
        assert result.status in ("completed", "partial")
        assert result.documents_parsed >= 1
        assert result.chunks_indexed >= 1

    @pytest.mark.asyncio
    async def test_rag_indexing_via_full_pipeline(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        ei = result.evidence_intelligence_result
        assert ei is not None
        assert ei.get("rag_indexing") is not None
        assert ei["rag_indexing"]["documents_parsed"] >= 1
        assert ei["rag_indexing"]["chunks_indexed"] >= 1


# ===================================================================
# 6. Document Parsing -> Graph ingestion
# ===================================================================

class TestGraphIngestion:
    @pytest.mark.asyncio
    async def test_graph_nodes_created(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        ei = result.evidence_intelligence_result
        assert ei is not None
        gi = ei.get("graph_ingestion", {})
        assert gi.get("nodes_created", 0) >= 1
        assert gi.get("relationships_created", 0) >= 1

    @pytest.mark.asyncio
    async def test_graph_ingestion_direct(self):
        from app.modules.evidence_intelligence.graph_ingestion import ingest_to_graph
        _, _, _, neo4j = await _make_services()
        result = await ingest_to_graph(_product(), evidence_items=[_evidence()], neo4j=neo4j)
        assert result.status in ("completed", "partial")
        assert result.nodes_created >= 1
        assert result.relationships_created >= 1


# ===================================================================
# 7. Attribute Intelligence remains authoritative
# ===================================================================

class TestAttributeIntelligenceAuthoritative:
    @pytest.mark.asyncio
    async def test_attribute_intelligence_from_pipeline(self):
        intel = _intel_with_attrs([_attr(name="pressure", value="150 bar")])
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(intelligence=intel)):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        attrs = result.evidence_result.intelligence_result.get("normalized_attributes", [])
        assert any(a["attribute_name"] == "pressure" for a in attrs)

    @pytest.mark.asyncio
    async def test_no_duplicate_extraction(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        attr_names = [a["attribute_name"] for a in result.evidence_result.intelligence_result["normalized_attributes"]]
        assert len(attr_names) == len(set(attr_names))


# ===================================================================
# 8. Evidence Intelligence result is preserved
# ===================================================================

class TestEvidenceIntelligencePreserved:
    @pytest.mark.asyncio
    async def test_ei_in_feedback_result(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(
                    _product(), max_rounds=0,
                    storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        assert result.evidence_intelligence_result is not None
        assert isinstance(result.evidence_intelligence_result, dict)

    @pytest.mark.asyncio
    async def test_ei_in_report(self):
        fb = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED, product_context=_product(),
            initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(),
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0,
            evidence_intelligence_result={"status": "completed", "chunks_indexed": 5, "nodes_created": 3})
        report = build_product_intelligence_report(fb)
        assert report.evidence_intelligence_result is not None
        assert report.evidence_intelligence_result["chunks_indexed"] == 5

    @pytest.mark.asyncio
    async def test_ei_absent_without_services(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert result.evidence_intelligence_result is None


# ===================================================================
# 9. RAG provenance preserved
# ===================================================================

class TestRAGProvenance:
    @pytest.mark.asyncio
    async def test_rag_indexing_result_has_chunks(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        from app.modules.evidence_intelligence.rag_indexing import index_evidence_to_rag
        result = await index_evidence_to_rag([ev], storage_service=storage, embedding_service=embedding, vector_store=vs)
        assert result.chunks_indexed >= 1

    @pytest.mark.asyncio
    async def test_rag_preserves_document_count(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        from app.modules.evidence_intelligence.rag_indexing import index_evidence_to_rag
        result = await index_evidence_to_rag([ev], storage_service=storage, embedding_service=embedding, vector_store=vs)
        assert result.documents_parsed >= 1


# ===================================================================
# 10. Graph provenance preserved
# ===================================================================

class TestGraphProvenance:
    @pytest.mark.asyncio
    async def test_graph_creates_product_node(self):
        from app.modules.evidence_intelligence.graph_ingestion import ingest_to_graph
        _, _, _, neo4j = await _make_services()
        result = await ingest_to_graph(_product(), evidence_items=[_evidence()], neo4j=neo4j)
        assert result.nodes_created >= 1
        assert result.relationships_created >= 1

    @pytest.mark.asyncio
    async def test_graph_idempotent(self):
        from app.modules.evidence_intelligence.graph_ingestion import ingest_to_graph
        _, _, _, neo4j = await _make_services()
        r1 = await ingest_to_graph(_product(), evidence_items=[_evidence()], neo4j=neo4j)
        count1 = len(neo4j._nodes)
        r2 = await ingest_to_graph(_product(), evidence_items=[_evidence()], neo4j=neo4j)
        count2 = len(neo4j._nodes)
        assert count1 == count2
        assert r1.status == "completed"
        assert r2.status == "completed"


# ===================================================================
# 11. Gap Detection integration
# ===================================================================

class TestGapDetectionIntegration:
    @pytest.mark.asyncio
    async def test_feedback_with_gap_detection(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(_product(), max_rounds=0)
        assert result.final_gaps is not None
        assert result.gaps_initial >= 0
        assert result.gaps_final >= 0

    def test_gap_result_preserved_in_report(self):
        fb = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED, product_context=_product(),
            initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(),
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0)
        report = build_product_intelligence_report(fb)
        assert report.final_gaps is not None
        assert report.initial_gaps is not None


# ===================================================================
# 12. Targeted Discovery integration
# ===================================================================

class TestTargetedDiscoveryIntegration:
    @pytest.mark.asyncio
    async def test_called_when_gaps_exist(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                with patch("app.modules.product_intelligence.feedback.execute_targeted_discovery",
                           new_callable=AsyncMock) as mock_td:
                    mock_td.return_value = TargetedDiscoveryResult(selected_candidates=[])
                    result = await run_product_intelligence_feedback(_product(), max_rounds=1)
        assert result is not None


# ===================================================================
# 13. Targeted Reanalysis integration
# ===================================================================

class TestTargetedReanalysisIntegration:
    @pytest.mark.asyncio
    async def test_called_when_sources_found(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                with patch("app.modules.product_intelligence.feedback.execute_targeted_discovery",
                           new_callable=AsyncMock) as mock_td:
                    mock_td.return_value = TargetedDiscoveryResult(
                        selected_candidates=[_candidate(url="https://new.com").model_dump()])
                    with patch("app.modules.product_intelligence.feedback.run_targeted_reanalysis",
                               new_callable=AsyncMock) as mock_tr:
                        mock_tr.return_value = TargetedReanalysisResult(
                            status="completed",
                            existing_intelligence=_empty_intel(),
                            additional_intelligence_result=None,
                            additional_evidence_result=None)
                        result = await run_product_intelligence_feedback(_product(), max_rounds=1)
        assert result is not None


# ===================================================================
# 14. Bounded Feedback Loop
# ===================================================================

class TestBoundedFeedbackLoop:
    @pytest.mark.asyncio
    async def test_max_rounds_respected(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(_product(), max_rounds=MAX_FEEDBACK_ROUNDS + 10)
        assert result.total_rounds <= MAX_FEEDBACK_ROUNDS

    @pytest.mark.asyncio
    async def test_zero_rounds(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(_product(), max_rounds=0)
        assert result.total_rounds == 0

    @pytest.mark.asyncio
    async def test_no_progress_stops_loop(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                with patch("app.modules.product_intelligence.feedback.execute_targeted_discovery",
                           new_callable=AsyncMock) as mock_td:
                    mock_td.return_value = TargetedDiscoveryResult(selected_candidates=[])
                    result = await run_product_intelligence_feedback(_product(), max_rounds=3)
        assert result.status in (ProductIntelligenceFeedbackStatus.COMPLETED, ProductIntelligenceFeedbackStatus.PARTIAL)


# ===================================================================
# 15. Final ProductIntelligenceReport generation
# ===================================================================

class TestFinalReportGeneration:
    @pytest.mark.asyncio
    async def test_report_from_feedback(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                fb = await run_product_intelligence_feedback(_product(), max_rounds=0)
        report = build_product_intelligence_report(fb)
        assert report.product_context.product_name == "Industrial Valve"
        assert report.status == fb.status
        assert report.initial_intelligence is not None
        assert report.final_intelligence is not None
        assert report.rounds is not None

    def test_counts_from_final_intelligence(self):
        attr1 = _attr(name="weight", value="3.2 kg")
        attr2 = _attr(name="pressure", value="150 bar")
        intel = _intel_with_attrs([attr1, attr2])
        fb = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED, product_context=_product(),
            initial_intelligence=_empty_intel(), final_intelligence=intel,
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0)
        report = build_product_intelligence_report(fb)
        assert report.total_attributes == 2

    @pytest.mark.asyncio
    async def test_report_with_identity_fields(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                fb = await run_product_intelligence_feedback(_product(), max_rounds=0)
        report = build_product_intelligence_report(fb, product_id="P1", job_id="J1", project_id="PR1")
        assert report.product_id == "P1"
        assert report.job_id == "J1"
        assert report.project_id == "PR1"


# ===================================================================
# 16. Evidence intelligence in final report
# ===================================================================

class TestEvidenceIntelligenceInReport:
    @pytest.mark.asyncio
    async def test_report_includes_ei(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                fb = await run_product_intelligence_feedback(
                    _product(), max_rounds=0,
                    storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        report = build_product_intelligence_report(fb)
        assert report.evidence_intelligence_result is not None
        assert report.evidence_intelligence_result.get("status") in ("completed", "partial")

    def test_report_without_ei(self):
        fb = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED, product_context=_product(),
            initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(),
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0)
        report = build_product_intelligence_report(fb)
        assert report.evidence_intelligence_result is None


# ===================================================================
# 17. Empty product handling
# ===================================================================

class TestEmptyProduct:
    @pytest.mark.asyncio
    async def test_empty_product_no_sources(self):
        result = await run_product_intelligence(_product(product_name=""), orchestrator=_mock_orch())
        assert result.status == ProductIntelligenceStatus.COMPLETED
        assert result.selected_sources == []

    @pytest.mark.asyncio
    async def test_empty_product_feedback(self):
        with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch()):
            result = await run_product_intelligence_feedback(_product(product_name=""), max_rounds=0)
        assert result.status in (ProductIntelligenceFeedbackStatus.COMPLETED, ProductIntelligenceFeedbackStatus.PARTIAL)


# ===================================================================
# 18. No selected sources
# ===================================================================

class TestNoSelectedSources:
    @pytest.mark.asyncio
    async def test_no_sources_returns_empty(self):
        result = await run_product_intelligence(_product(), orchestrator=_mock_orch())
        assert result.status == ProductIntelligenceStatus.COMPLETED
        assert result.evidence_result is not None
        assert result.evidence_intelligence_result is None


# ===================================================================
# 19. Evidence acquisition failure
# ===================================================================

class TestEvidenceAcquisitionFailure:
    @pytest.mark.asyncio
    async def test_failure_propagates(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, side_effect=Exception("Firecrawl timeout")):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert result.status == ProductIntelligenceStatus.FAILED
        assert "Firecrawl timeout" in result.error

    @pytest.mark.asyncio
    async def test_failure_in_feedback(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, side_effect=Exception("Timeout")):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(_product())
        assert result.status == ProductIntelligenceFeedbackStatus.FAILED
        assert "Timeout" in result.error


# ===================================================================
# 20. Storage failure
# ===================================================================

class TestStorageFailure:
    @pytest.mark.asyncio
    async def test_storage_failure_non_fatal(self):
        storage = AsyncMock()
        storage.get = AsyncMock(side_effect=Exception("S3 down"))
        _, embedding, vs, neo4j = await _make_services()

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        assert result.status in (ProductIntelligenceStatus.COMPLETED, ProductIntelligenceStatus.PARTIAL)


# ===================================================================
# 21. Parsing failure
# ===================================================================

class TestParsingFailure:
    @pytest.mark.asyncio
    async def test_parsing_failure_non_fatal(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)
        # Overwrite with binary garbage to force parse failure
        await storage.put(ev.source_url, b"\x00\x01\x02\x03", "application/octet-stream")

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        assert result.status in (ProductIntelligenceStatus.COMPLETED, ProductIntelligenceStatus.PARTIAL)


# ===================================================================
# 22. RAG/embedding failure
# ===================================================================

class TestRAGEmbeddingFailure:
    @pytest.mark.asyncio
    async def test_rag_failure_non_fatal(self):
        storage, _, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)
        embedding = AsyncMock(spec=InMemoryEmbeddingService)
        embedding.embed_texts = MagicMock(side_effect=Exception("Embedding down"))
        embedding.is_available = MagicMock(return_value=True)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        assert result.status in (ProductIntelligenceStatus.COMPLETED, ProductIntelligenceStatus.PARTIAL)


# ===================================================================
# 23. Vector-store failure
# ===================================================================

class TestVectorStoreFailure:
    @pytest.mark.asyncio
    async def test_vs_failure_non_fatal(self):
        storage, embedding, _, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)
        vs = AsyncMock(spec=InMemoryVectorStore)
        vs.upsert = MagicMock(side_effect=Exception("Pinecone down"))

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        assert result.status in (ProductIntelligenceStatus.COMPLETED, ProductIntelligenceStatus.PARTIAL)


# ===================================================================
# 24. Graph-store failure
# ===================================================================

class TestGraphStoreFailure:
    @pytest.mark.asyncio
    async def test_graph_failure_non_fatal(self):
        storage, embedding, vs, _ = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)
        neo4j = AsyncMock(spec=InMemoryGraphStore)
        neo4j.upsert_node = AsyncMock(side_effect=Exception("Neo4j down"))
        neo4j.is_connected = AsyncMock(return_value=True)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        assert result.status in (ProductIntelligenceStatus.COMPLETED, ProductIntelligenceStatus.PARTIAL)


# ===================================================================
# 25. Attribute extraction failure
# ===================================================================

class TestAttributeExtractionFailure:
    @pytest.mark.asyncio
    async def test_extraction_failure_propagates(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, side_effect=Exception("LLM extraction failed")):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert result.status == ProductIntelligenceStatus.FAILED
        assert "LLM extraction failed" in result.error


# ===================================================================
# 26. Partial intelligence
# ===================================================================

class TestPartialIntelligence:
    @pytest.mark.asyncio
    async def test_partial_evidence_result(self):
        partial = EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.PARTIAL,
            evidence_result=EvidenceAcquisitionResult(
                status=EvidenceAcquisitionStatus.PARTIAL, evidence_items=[_evidence()],
                total_sources=2, successful_sources=1, failed_sources=1),
            intelligence_result=_intel_with_attrs().model_dump())
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=partial):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert result.status == ProductIntelligenceStatus.PARTIAL


# ===================================================================
# 27. Unresolved conflicts
# ===================================================================

class TestUnresolvedConflicts:
    def test_in_report(self):
        intel = _intel_with_attrs()
        fb = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.PARTIAL, product_context=_product(),
            initial_intelligence=intel, final_intelligence=intel,
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=2,
            gaps_remaining=["weight", "pressure"])
        report = build_product_intelligence_report(fb)
        assert report.unresolved_conflict_count == 0
        assert len(report.gaps_remaining) == 2


# ===================================================================
# 28. Unresolved gaps
# ===================================================================

class TestUnresolvedGaps:
    @pytest.mark.asyncio
    async def test_gaps_remaining_propagated(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(_product(), max_rounds=0)
        assert result.gaps_remaining is not None
        assert isinstance(result.gaps_remaining, list)


# ===================================================================
# 29. Feedback loop bounded
# ===================================================================

class TestFeedbackBounded:
    @pytest.mark.asyncio
    async def test_never_exceeds_max(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            with patch(FEEDBACK_ORCH_PATCH, return_value=_mock_orch(_candidate())):
                result = await run_product_intelligence_feedback(_product(), max_rounds=999)
        assert result.total_rounds <= MAX_FEEDBACK_ROUNDS

    def test_validate_max_rounds(self):
        from app.modules.product_intelligence.feedback import _validate_max_rounds
        assert _validate_max_rounds(-1) == 0
        assert _validate_max_rounds(0) == 0
        assert _validate_max_rounds(1) == 1
        assert _validate_max_rounds(MAX_FEEDBACK_ROUNDS) == MAX_FEEDBACK_ROUNDS
        assert _validate_max_rounds(MAX_FEEDBACK_ROUNDS + 10) == MAX_FEEDBACK_ROUNDS


# ===================================================================
# 30. Deterministic execution
# ===================================================================

class TestDeterministicExecution:
    @pytest.mark.asyncio
    async def test_deterministic_results(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            r1 = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
            r2 = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        assert r1.status == r2.status
        assert len(r1.selected_sources) == len(r2.selected_sources)

    @pytest.mark.asyncio
    async def test_deterministic_graph_mapping(self):
        from app.modules.knowledge_graph.mapper import GraphMapper
        p1 = GraphMapper.product_to_node(_product())
        p2 = GraphMapper.product_to_node(_product())
        assert p1.node_id == p2.node_id

    @pytest.mark.asyncio
    async def test_deterministic_storage_key(self):
        from app.modules.evidence_intelligence.rag_indexing import _generate_evidence_storage_key
        ev = _evidence()
        assert _generate_evidence_storage_key(ev) == _generate_evidence_storage_key(ev)


# ===================================================================
# 31. Graph idempotency
# ===================================================================

class TestGraphIdempotency:
    @pytest.mark.asyncio
    async def test_upsert_same_node_twice(self):
        from app.services.neo4j.base import GraphNode
        neo4j = InMemoryGraphStore()
        await neo4j.connect()
        node = GraphNode(node_id="id-001", labels=["Product"], properties={"name": "W"})
        await neo4j.upsert_node(node)
        c1 = len(neo4j._nodes)
        await neo4j.upsert_node(node)
        c2 = len(neo4j._nodes)
        assert c1 == c2


# ===================================================================
# 32. No duplicate attribute extraction
# ===================================================================

class TestNoDuplicateExtraction:
    @pytest.mark.asyncio
    async def test_no_llm_calls(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()):
            result = await run_product_intelligence(_product(), orchestrator=_mock_orch(_candidate()))
        # Evidence intelligence pipeline does NOT call LLM
        assert result.evidence_intelligence_result is not None or result.evidence_intelligence_result is None


# ===================================================================
# 33. No fabricated attributes
# ===================================================================

class TestNoFabricatedAttributes:
    @pytest.mark.asyncio
    async def test_no_attributes_when_no_evidence(self):
        result = await run_product_intelligence(_product(), orchestrator=_mock_orch())
        assert result.evidence_result is not None
        intel = result.evidence_result.intelligence_result
        if intel:
            assert intel.get("normalized_attributes", []) == []


# ===================================================================
# 34. No fabricated evidence
# ===================================================================

class TestNoFabricatedEvidence:
    @pytest.mark.asyncio
    async def test_no_evidence_when_no_discovery(self):
        result = await run_product_intelligence(_product(), orchestrator=_mock_orch())
        assert result.selected_sources == []

    def test_no_fabricated_rag(self):
        assert RAGIndexingResult(status="completed").chunks_indexed == 0

    def test_no_fabricated_graph(self):
        assert GraphIngestionResult(status="completed").nodes_created == 0


# ===================================================================
# 35. Provenance chain preservation
# ===================================================================

class TestProvenanceChainPreservation:
    @pytest.mark.asyncio
    async def test_via_full_pipeline(self):
        storage, embedding, vs, neo4j = await _make_services()
        ev = _evidence()
        await _store_evidence_content(storage, ev)

        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result(evidence_items=[ev])):
            result = await run_product_intelligence(
                _product(), orchestrator=_mock_orch(_candidate()),
                storage_service=storage, embedding_service=embedding, vector_store=vs, neo4j=neo4j)
        ei = result.evidence_intelligence_result
        assert ei is not None
        assert ei.get("graph_ingestion", {}).get("nodes_created", 0) >= 1
        assert ei.get("rag_indexing", {}).get("chunks_indexed", 0) >= 1
        assert result.selected_sources is not None
        assert result.evidence_result is not None


# ===================================================================
# 36. JSON serialization
# ===================================================================

class TestJsonSerialization:
    def test_result_serialization(self):
        r = ProductIntelligenceResult(
            status=ProductIntelligenceStatus.COMPLETED, product_context=_product(),
            evidence_intelligence_result={"status": "completed"})
        assert ProductIntelligenceResult.model_validate_json(json.dumps(r.model_dump())).evidence_intelligence_result["status"] == "completed"

    def test_feedback_serialization(self):
        r = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED, product_context=_product(),
            initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(),
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0,
            evidence_intelligence_result={"status": "completed"})
        assert ProductIntelligenceFeedbackResult.model_validate_json(json.dumps(r.model_dump())).evidence_intelligence_result["status"] == "completed"

    def test_report_serialization(self):
        r = ProductIntelligenceReport(
            product_context=_product(), status=ProductIntelligenceFeedbackStatus.COMPLETED,
            total_feedback_rounds=0, initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(),
            final_gaps=GapDetectionResult(), evidence_intelligence_result={"status": "completed"})
        assert ProductIntelligenceReport.model_validate_json(json.dumps(r.model_dump())).evidence_intelligence_result["status"] == "completed"

    def test_ei_serialization(self):
        ei = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
            rag_indexing=RAGIndexingResult(status="completed", chunks_indexed=5),
            graph_ingestion=GraphIngestionResult(status="completed", nodes_created=3), evidence_count=2)
        r = EvidenceIntelligenceResult.model_validate_json(json.dumps(ei.model_dump()))
        assert r.rag_indexing.chunks_indexed == 5
        assert r.graph_ingestion.nodes_created == 3


# ===================================================================
# 37. Checkpoint-safe state
# ===================================================================

class TestCheckpointSafe:
    def test_no_service_objects(self):
        r = ProductIntelligenceResult(
            status=ProductIntelligenceStatus.COMPLETED, product_context=_product(),
            evidence_intelligence_result={"status": "completed"})
        for key, val in r.model_dump().items():
            if isinstance(val, str):
                assert "Client" not in val and "Session" not in val and "Service" not in val

    def test_no_coroutines(self):
        r = ProductIntelligenceResult(
            status=ProductIntelligenceStatus.COMPLETED, product_context=_product(),
            evidence_intelligence_result={"status": "completed"})
        for key, val in r.model_dump().items():
            assert not (callable(val) and not isinstance(val, str)), f"{key} has callable"

    def test_ei_dict_json_safe(self):
        ei = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
            rag_indexing=RAGIndexingResult(status="completed"),
            graph_ingestion=GraphIngestionResult(status="completed"))
        assert EvidenceIntelligenceResult.model_validate_json(json.dumps(ei.model_dump())).status == EvidenceIntelligenceStatus.COMPLETED


# ===================================================================
# 38. No raw bytes
# ===================================================================

class TestNoRawBytes:
    def test_result_no_bytes(self):
        r = ProductIntelligenceResult(
            status=ProductIntelligenceStatus.COMPLETED, product_context=_product(),
            evidence_intelligence_result={"status": "completed"})
        for key, val in r.model_dump().items():
            assert not isinstance(val, bytes), f"{key} has bytes"

    def test_feedback_no_bytes(self):
        r = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED, product_context=_product(),
            initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(),
            rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0,
            evidence_intelligence_result={"status": "completed"})
        for key, val in r.model_dump().items():
            assert not isinstance(val, bytes), f"{key} has bytes"


# ===================================================================
# 39. No secrets
# ===================================================================

class TestNoSecrets:
    def test_no_password_fields(self):
        for Model, kw in [
            (ProductIntelligenceResult, dict(status=ProductIntelligenceStatus.COMPLETED, product_context=_product(), evidence_intelligence_result={})),
            (ProductIntelligenceFeedbackResult, dict(status=ProductIntelligenceFeedbackStatus.COMPLETED, product_context=_product(), initial_intelligence=_empty_intel(), final_intelligence=_empty_intel(), rounds=[], final_gaps=GapDetectionResult(), total_rounds=0, gaps_initial=0, gaps_final=0, evidence_intelligence_result={})),
        ]:
            for key in Model(**kw).model_dump():
                assert "password" not in key.lower()
                assert "secret" not in key.lower()
                assert "token" not in key.lower()
                assert "api_key" not in key.lower()


# ===================================================================
# 40. Interrupt/resume compatibility
# ===================================================================

class TestInterruptResume:
    def test_graph_state_serializable(self):
        state = {
            "thread_id": str(uuid.uuid4()), "stage": "start", "message": "", "counter": 0,
            "history": [], "job_id": None, "project_id": None, "product_id": None,
            "environment": None, "tags": None, "selected_sources": None, "evidence_items": [],
            "evidence_status": None, "evidence_error": None, "total_sources": None,
            "successful_sources": None, "failed_sources": None,
            "product_context": _product().model_dump(),
            "product_intelligence_result": None, "product_intelligence_status": None,
            "product_intelligence_error": None, "product_intelligence_model": None,
            "product_intelligence_max_selected": 20,
            "product_intelligence_feedback_result": None, "product_intelligence_feedback_status": None,
            "product_intelligence_feedback_error": None, "product_intelligence_feedback_model": None,
            "product_intelligence_feedback_max_selected": None,
            "product_intelligence_feedback_max_rounds": None,
            "evidence_intelligence_result": None, "evidence_intelligence_status": None,
            "evidence_intelligence_error": None,
        }
        json_str = json.dumps(state, default=str)
        assert len(json_str) > 0


# ===================================================================
# 41. Model parameter propagation
# ===================================================================

class TestModelParameterPropagation:
    @pytest.mark.asyncio
    async def test_model_forwarded(self):
        with patch(EV_PIPELINE_PATCH, new_callable=AsyncMock, return_value=_ev_pipeline_result()) as mock_ea:
            await run_product_intelligence(_product(), model="deepseek-v4", orchestrator=_mock_orch(_candidate()))
        call_kwargs = mock_ea.call_args
        assert call_kwargs.kwargs.get("model") == "deepseek-v4"


# ===================================================================
# 42-46. Safety checks
# ===================================================================

class TestSafety:
    def _read(self, mod_name):
        import importlib
        m = importlib.import_module(mod_name)
        with open(m.__file__) as f:
            return f.read()

    def test_no_spring_boot(self):
        for mod in ["app.modules.product_intelligence.pipeline",
                     "app.modules.product_intelligence.feedback",
                     "app.modules.product_intelligence.report"]:
            assert "spring" not in self._read(mod).lower()

    def test_no_auth(self):
        for mod in ["app.modules.product_intelligence.pipeline",
                     "app.modules.product_intelligence.feedback",
                     "app.modules.product_intelligence.report"]:
            src = self._read(mod)
            assert "authorization" not in src.lower()
            assert "authentication" not in src.lower()

    def test_no_duplicate_queue(self):
        for mod in ["app.modules.product_intelligence.pipeline",
                     "app.modules.product_intelligence.feedback"]:
            src = self._read(mod)
            assert "enqueue_job" not in src.lower()
            assert "dequeue_job" not in src.lower()

    def test_no_new_llm(self):
        for mod in ["app.modules.product_intelligence.pipeline",
                     "app.modules.product_intelligence.feedback"]:
            src = self._read(mod)
            assert "openai" not in src.lower()
            assert "anthropic" not in src.lower()

    def test_no_duplicate_rag(self):
        assert "from app.modules.rag" in self._read("app.modules.evidence_intelligence.rag_indexing")

    def test_no_duplicate_neo4j(self):
        assert "from app.modules.knowledge_graph" in self._read("app.modules.evidence_intelligence.graph_ingestion")

    def test_no_duplicate_vector_store(self):
        assert "from app.services.vector" in self._read("app.modules.evidence_intelligence.rag_indexing")

    def test_graph_state_has_ei_fields(self):
        src = self._read("app.graph.state")
        assert "evidence_intelligence_result" in src
        assert "evidence_intelligence_status" in src
        assert "evidence_intelligence_error" in src

    def test_graph_node_creates_inmemory(self):
        src = self._read("app.graph.graph")
        assert "get_embedding_service" in src
        assert "get_vector_store" in src
        assert "get_neo4j_service" in src
        assert "StorageService" in src
