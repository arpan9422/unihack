"""Focused tests for persistence mapping layer (Step 9M-A).

Tests verify all deterministic mappings from pipeline results to database
row dicts, including enum mapping, provenance preservation, conflict
preservation, JSON serialization, determinism, no mutation, no fabricated
values/IDs, and schema-boundary compliance.

No real LLM, Firecrawl, Supabase, Langfuse, or network calls are made.
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Dict, Optional

import pytest

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    EnrichmentStatus,
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
    ResolvedAttribute,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.gap_detection.models import (
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)
from app.modules.product_intelligence.persistence.db_enums import (
    DBAttributeStatus,
    DBConflictStatus,
    DBConflictType,
    DBExtractionMethod,
    DBJobStatus,
    DBJobType,
    DBResolutionMethod,
    DBReportFormat,
    DBReportStatus,
    DBReportType,
    DBSourceType,
    DBValidationStatus,
    map_attribute_validation_to_db_status,
    map_conflict_type,
    map_resolution_method,
    map_source_type,
    map_validation_status,
)
from app.modules.product_intelligence.persistence.mapper import (
    AttributeEvidenceRow,
    ConflictCandidateRow,
    ConflictRow,
    JobEventRow,
    JobRow,
    ProductAttributeRow,
    ProductRow,
    ReportRow,
    SourceRow,
    build_result_summary,
    map_candidate_source,
    map_conflict,
    map_conflict_candidate,
    map_evidence_item,
    map_enriched_attribute,
    map_extracted_attribute,
    map_job_event,
    map_job_row,
    map_job_status_from_execution,
    map_pipeline_stage,
    map_product_context,
    map_report_row,
    map_selected_source,
    map_attribute_evidence,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _uuid() -> uuid.UUID:
    return uuid.uuid4()


def _product_ctx(**overrides) -> ProductContext:
    defaults = dict(
        product_name="Widget Pro",
        brand="WidgetCorp",
        model_number="WP-2000",
        category="widgets",
    )
    defaults.update(overrides)
    return ProductContext(**defaults)


def _attr(name="weight", value="2.5 kg", confidence=0.85,
          status=ExtractionStatus.EXTRACTED) -> ExtractedAttribute:
    return ExtractedAttribute(
        attribute_name=name,
        value=value,
        confidence=confidence,
        status=status,
        evidence_source_url="https://example.com/1",
    )


def _candidate_source(**overrides) -> CandidateSource:
    defaults = dict(
        url="https://example.com/specs",
        source_type="official",
        title="Specs",
        domain="example.com",
    )
    defaults.update(overrides)
    return CandidateSource(**defaults)


def _selected_source(**overrides) -> SelectedSource:
    defaults = dict(
        normalized_url="https://example.com/specs",
        source_type="official",
        title="Specs",
        domain="example.com",
        selection_rank=1,
        selection_reason="official source",
    )
    defaults.update(overrides)
    return SelectedSource(**defaults)


def _evidence_item(url="https://example.com/1", **overrides) -> EvidenceItem:
    defaults = dict(
        source_url=url,
        source_type="official",
        title="Product Page",
        domain="example.com",
        markdown="# Product",
        content_hash="abc123",
        status=EvidenceItemStatus.SUCCESS,
        http_status=200,
        content_length=10,
        acquired_at="2026-08-15T10:00:00+00:00",
        selection_rank=1,
        selection_reason="official source",
        search_provenance={"query": "test"},
        metadata={},
    )
    defaults.update(overrides)
    return EvidenceItem(**defaults)


def _validation(attr_name="weight", is_valid=True) -> AttributeValidationResult:
    return AttributeValidationResult(
        attribute=_attr(attr_name),
        is_valid=is_valid,
        validation_status=ValidationStatus.VALID if is_valid else ValidationStatus.INVALID,
    )


def _conflict(attr_name="weight") -> AttributeConflict:
    return AttributeConflict(
        attribute_name=attr_name,
        conflict_type=ConflictType.CONFLICT,
        values=[
            ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8),
            ConflictValue(value="3.0 kg", evidence_source_url="https://b.com", confidence=0.7),
        ],
    )


def _resolution(attr_name="weight", status=ResolutionStatus.RESOLVED) -> ResolutionResult:
    resolved_attr = None
    if status == ResolutionStatus.RESOLVED:
        resolved_attr = ResolvedAttribute(
            attribute_name=attr_name,
            value="2.5 kg",
            resolution_status=status,
            resolution_method=ResolutionMethod.SOURCE_PRIORITY,
            confidence=0.8,
            evidence_source_url="https://a.com",
        )
    return ResolutionResult(
        attribute_name=attr_name,
        status=status,
        resolved_attribute=resolved_attr,
        conflict=_conflict(attr_name),
    )


# ---------------------------------------------------------------------------
# 1. ProductContext → products
# ---------------------------------------------------------------------------

class TestProductContextMapping:
    def test_returns_product_row(self):
        pid, proj = _uuid(), _uuid()
        row = map_product_context(pid, proj, _product_ctx())
        assert isinstance(row, ProductRow)

    def test_product_id_preserved(self):
        pid = _uuid()
        row = map_product_context(pid, _uuid(), _product_ctx())
        assert row.id == pid

    def test_project_id_preserved(self):
        proj = _uuid()
        row = map_product_context(_uuid(), proj, _product_ctx())
        assert row.project_id == proj

    def test_product_name_preserved(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.product_name == "Widget Pro"

    def test_brand_preserved(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.brand == "WidgetCorp"

    def test_model_number_preserved(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.model_number == "WP-2000"

    def test_category_preserved(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.category == "widgets"

    def test_manufacturer_preserved(self):
        ctx = _product_ctx(manufacturer="WidgetInc")
        row = map_product_context(_uuid(), _uuid(), ctx)
        assert row.manufacturer == "WidgetInc"

    def test_description_none_by_default(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.description is None

    def test_description_preserved(self):
        ctx = _product_ctx(description="A pro widget")
        row = map_product_context(_uuid(), _uuid(), ctx)
        assert row.description == "A pro widget"

    def test_status_draft_by_default(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.status == "DRAFT"

    def test_sku_or_id_none_by_default(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.sku_or_id is None

    def test_overall_confidence_none_by_default(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        assert row.overall_confidence is None


# ---------------------------------------------------------------------------
# 2. Job execution → jobs
# ---------------------------------------------------------------------------

class TestJobRowMapping:
    def test_returns_job_row(self):
        row = map_job_row(_uuid(), _uuid(), _uuid())
        assert isinstance(row, JobRow)

    def test_ids_preserved(self):
        jid, pid, prid = _uuid(), _uuid(), _uuid()
        row = map_job_row(jid, pid, prid)
        assert row.id == jid
        assert row.project_id == pid
        assert row.product_id == prid

    def test_status_default_queued(self):
        row = map_job_row(_uuid(), _uuid(), _uuid())
        assert row.status == DBJobStatus.QUEUED

    def test_status_override(self):
        row = map_job_row(_uuid(), _uuid(), _uuid(), status=DBJobStatus.RUNNING)
        assert row.status == DBJobStatus.RUNNING

    def test_job_type_default(self):
        row = map_job_row(_uuid(), _uuid(), _uuid())
        assert row.job_type == DBJobType.FULL_ENRICHMENT

    def test_job_type_override(self):
        row = map_job_row(_uuid(), _uuid(), _uuid(), job_type=DBJobType.RE_EVALUATION)
        assert row.job_type == DBJobType.RE_EVALUATION

    def test_progress_default_zero(self):
        row = map_job_row(_uuid(), _uuid(), _uuid())
        assert row.progress == 0

    def test_error_message_none_by_default(self):
        row = map_job_row(_uuid(), _uuid(), _uuid())
        assert row.error_message is None

    def test_error_message_preserved(self):
        row = map_job_row(_uuid(), _uuid(), _uuid(), error_message="Failed")
        assert row.error_message == "Failed"

    def test_input_snapshot_preserved(self):
        snap = {"product_name": "Test"}
        row = map_job_row(_uuid(), _uuid(), _uuid(), input_snapshot=snap)
        assert row.input_snapshot == snap

    def test_result_summary_preserved(self):
        summary = {"total_attributes": 5}
        row = map_job_row(_uuid(), _uuid(), _uuid(), result_summary=summary)
        assert row.result_summary == summary


class TestJobStatusMapping:
    def test_completed(self):
        assert map_job_status_from_execution("COMPLETED") == DBJobStatus.COMPLETED

    def test_failed(self):
        assert map_job_status_from_execution("FAILED") == DBJobStatus.FAILED

    def test_interrupted_maps_to_cancelled(self):
        assert map_job_status_from_execution("INTERRUPTED") == DBJobStatus.CANCELLED

    def test_unknown_maps_to_failed(self):
        assert map_job_status_from_execution("UNKNOWN") == DBJobStatus.FAILED


class TestPipelineStageMapping:
    def test_completed_maps_to_report_generation(self):
        assert map_pipeline_stage("COMPLETED") == "REPORT_GENERATION"

    def test_completed_matches_pipeline_stage_enum(self):
        from app.schemas.enums import PipelineStage
        assert map_pipeline_stage("COMPLETED") == PipelineStage.REPORT_GENERATION.value

    def test_failed_maps_to_none(self):
        assert map_pipeline_stage("FAILED") is None

    def test_interrupted_maps_to_none(self):
        assert map_pipeline_stage("INTERRUPTED") is None

    def test_unknown_maps_to_none(self):
        assert map_pipeline_stage("UNKNOWN") is None


# ---------------------------------------------------------------------------
# 3. Job event mapping
# ---------------------------------------------------------------------------

class TestJobEventMapping:
    def test_returns_event_row(self):
        row = map_job_event(_uuid(), "STAGE_COMPLETED")
        assert isinstance(row, JobEventRow)

    def test_job_id_preserved(self):
        jid = _uuid()
        row = map_job_event(jid, "STAGE_COMPLETED")
        assert row.job_id == jid

    def test_event_type_preserved(self):
        row = map_job_event(_uuid(), "CONFLICT_DETECTED")
        assert row.event_type == "CONFLICT_DETECTED"

    def test_stage_none_by_default(self):
        row = map_job_event(_uuid(), "STAGE_COMPLETED")
        assert row.stage is None

    def test_stage_preserved(self):
        row = map_job_event(_uuid(), "STAGE_COMPLETED", stage="extraction")
        assert row.stage == "extraction"

    def test_message_preserved(self):
        row = map_job_event(_uuid(), "PROGRESS", message="50% done")
        assert row.message == "50% done"

    def test_progress_preserved(self):
        row = map_job_event(_uuid(), "PROGRESS", progress=75)
        assert row.progress == 75

    def test_payload_preserved(self):
        payload = {"attributes_found": 3}
        row = map_job_event(_uuid(), "EXTRACTION_COMPLETE", payload=payload)
        assert row.payload == payload


# ---------------------------------------------------------------------------
# 4. Source mapping
# ---------------------------------------------------------------------------

class TestCandidateSourceMapping:
    def test_returns_source_row(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        assert isinstance(row, SourceRow)

    def test_ids_preserved(self):
        sid = _uuid()
        row = map_candidate_source(sid, _candidate_source())
        assert row.id == sid

    def test_url_preserved(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        assert row.url == "https://example.com/specs"

    def test_domain_name_preserved(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        assert row.domain_name == "example.com"

    def test_title_preserved(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        assert row.title == "Specs"

    def test_source_type_mapped(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        assert row.source_type == DBSourceType.MANUFACTURER_WEBSITE

    def test_product_id_optional(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        assert row.product_id is None

    def test_product_id_preserved(self):
        pid = _uuid()
        row = map_candidate_source(_uuid(), _candidate_source(), product_id=pid)
        assert row.product_id == pid

    def test_job_id_preserved(self):
        jid = _uuid()
        row = map_candidate_source(_uuid(), _candidate_source(), job_id=jid)
        assert row.job_id == jid

    def test_metadata_preserved(self):
        cs = _candidate_source(metadata={"key": "value"})
        row = map_candidate_source(_uuid(), cs)
        assert row.metadata == {"key": "value"}


class TestSelectedSourceMapping:
    def test_returns_source_row(self):
        row = map_selected_source(_uuid(), _selected_source())
        assert isinstance(row, SourceRow)

    def test_url_from_normalized_url(self):
        row = map_selected_source(_uuid(), _selected_source())
        assert row.url == "https://example.com/specs"

    def test_source_type_mapped(self):
        row = map_selected_source(_uuid(), _selected_source())
        assert row.source_type == DBSourceType.MANUFACTURER_WEBSITE


class TestEvidenceItemMapping:
    def test_returns_source_row(self):
        row = map_evidence_item(_uuid(), _evidence_item())
        assert isinstance(row, SourceRow)

    def test_url_preserved(self):
        row = map_evidence_item(_uuid(), _evidence_item())
        assert row.url == "https://example.com/1"

    def test_content_hash_preserved(self):
        row = map_evidence_item(_uuid(), _evidence_item())
        assert row.content_hash == "abc123"

    def test_domain_name_preserved(self):
        row = map_evidence_item(_uuid(), _evidence_item())
        assert row.domain_name == "example.com"


# ---------------------------------------------------------------------------
# 5. ExtractedAttribute → product_attributes
# ---------------------------------------------------------------------------

class TestExtractedAttributeMapping:
    def test_returns_product_attribute_row(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr())
        assert isinstance(row, ProductAttributeRow)

    def test_attribute_name_preserved(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr("weight"))
        assert row.attribute_name == "weight"

    def test_normalized_name_lowered(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr("Weight"))
        assert row.normalized_name == "weight"

    def test_normalized_name_underscored(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr("Product Weight"))
        assert row.normalized_name == "product_weight"

    def test_value_text_from_normalized_value(self):
        attr = _attr()
        attr.normalized_value = "2.5"
        row = map_extracted_attribute(_uuid(), _uuid(), attr)
        assert row.value_text == "2.5"

    def test_value_text_from_value(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(value="2.5 kg"))
        assert row.value_text == "2.5 kg"

    def test_value_number_parsed(self):
        attr = _attr(value="3.14")
        row = map_extracted_attribute(_uuid(), _uuid(), attr)
        assert row.value_number == 3.14

    def test_value_number_none_for_non_numeric(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(value="red"))
        assert row.value_number is None

    def test_value_unit_preserved(self):
        attr = _attr()
        attr.unit = "kg"
        row = map_extracted_attribute(_uuid(), _uuid(), attr)
        assert row.value_unit == "kg"

    def test_confidence_preserved(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(confidence=0.92))
        assert row.confidence == 0.92

    def test_status_valid_when_extracted(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr())
        assert row.status == DBAttributeStatus.UNVERIFIED

    def test_status_with_validation(self):
        v = _validation("weight", is_valid=True)
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(), validation_result=v)
        assert row.status == DBAttributeStatus.VERIFIED

    def test_status_with_conflict(self):
        v = _validation("weight", is_valid=True)
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(),
                                      validation_result=v, has_conflict=True)
        assert row.status == DBAttributeStatus.CONFLICT

    def test_validation_status_not_checked_by_default(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr())
        assert row.validation_status == DBValidationStatus.NOT_CHECKED

    def test_validation_status_from_validation(self):
        v = _validation("weight", is_valid=True)
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(), validation_result=v)
        assert row.validation_status == DBValidationStatus.PASSED


class TestEnrichedAttributeMapping:
    def test_returns_product_attribute_row(self):
        enriched = EnrichedAttribute(original=_attr(), enrichment_status=EnrichmentStatus.PENDING)
        row = map_enriched_attribute(_uuid(), _uuid(), enriched)
        assert isinstance(row, ProductAttributeRow)

    def test_preserves_original_attribute_name(self):
        enriched = EnrichedAttribute(original=_attr("color"), enrichment_status=EnrichmentStatus.PENDING)
        row = map_enriched_attribute(_uuid(), _uuid(), enriched)
        assert row.attribute_name == "color"


# ---------------------------------------------------------------------------
# 6. attribute_evidence mapping
# ---------------------------------------------------------------------------

class TestAttributeEvidenceMapping:
    def test_returns_attribute_evidence_row(self):
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), _attr())
        assert isinstance(row, AttributeEvidenceRow)

    def test_ids_preserved(self):
        eid, aid, sid = _uuid(), _uuid(), _uuid()
        row = map_attribute_evidence(eid, aid, sid, _attr())
        assert row.id == eid
        assert row.attribute_id == aid
        assert row.source_id == sid

    def test_source_url_preserved(self):
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), _attr())
        assert row.source_url == "https://example.com/1"

    def test_snippet_preserved(self):
        attr = _attr()
        attr.supporting_text = "The weight is 2.5 kg"
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), attr)
        assert row.snippet == "The weight is 2.5 kg"

    def test_confidence_preserved(self):
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), _attr(confidence=0.95))
        assert row.confidence == 0.95

    def test_extraction_method_web(self):
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), _attr())
        assert row.extraction_method == DBExtractionMethod.WEB_EXTRACTION

    def test_job_id_optional(self):
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), _attr())
        assert row.job_id is None

    def test_job_id_preserved(self):
        jid = _uuid()
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), _attr(), job_id=jid)
        assert row.job_id == jid

    def test_document_id_optional(self):
        row = map_attribute_evidence(_uuid(), _uuid(), _uuid(), _attr())
        assert row.document_id is None


# ---------------------------------------------------------------------------
# 7. Conflict mapping
# ---------------------------------------------------------------------------

class TestConflictMapping:
    def test_returns_conflict_row(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict())
        assert isinstance(row, ConflictRow)

    def test_ids_preserved(self):
        cid, pid, aid = _uuid(), _uuid(), _uuid()
        row = map_conflict(cid, pid, aid, _conflict())
        assert row.id == cid
        assert row.product_id == pid
        assert row.attribute_id == aid

    def test_status_open_by_default(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict())
        assert row.status == DBConflictStatus.OPEN

    def test_conflict_type_value_mismatch(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict())
        assert row.conflict_type == DBConflictType.VALUE_MISMATCH

    def test_description_contains_attribute_name(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict("weight"))
        assert "weight" in row.description

    def test_description_contains_values(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict())
        assert "2.5 kg" in row.description
        assert "3.0 kg" in row.description

    def test_description_contains_sources(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict())
        assert "https://a.com" in row.description
        assert "https://b.com" in row.description

    def test_resolved_status_from_resolution(self):
        res = _resolution("weight", ResolutionStatus.RESOLVED)
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict(), resolution=res)
        assert row.status == DBConflictStatus.RESOLVED

    def test_resolution_method_from_resolution(self):
        res = _resolution("weight", ResolutionStatus.RESOLVED)
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict(), resolution=res)
        assert row.resolution_method == DBResolutionMethod.MANUFACTURER_PRIORITY

    def test_resolved_value_from_resolution(self):
        res = _resolution("weight", ResolutionStatus.RESOLVED)
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict(), resolution=res)
        assert row.resolved_value is not None
        assert row.resolved_value == "2.5 kg"

    def test_resolution_reason_preserved(self):
        res = _resolution("weight", ResolutionStatus.RESOLVED)
        res.resolved_attribute.resolution_reason = "Source priority"
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict(), resolution=res)
        assert row.resolution_reason == "Source priority"

    def test_job_id_optional(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict())
        assert row.job_id is None

    def test_job_id_preserved(self):
        jid = _uuid()
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict(), job_id=jid)
        assert row.job_id == jid

    def test_attribute_name_preserved(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict("weight"))
        assert row.attribute_name == "weight"

    def test_normalized_name_preserved(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict("Product Weight"))
        assert row.normalized_name == "product_weight"


# ---------------------------------------------------------------------------
# 8. Conflict candidate mapping
# ---------------------------------------------------------------------------

class TestConflictCandidateMapping:
    def test_returns_candidate_row(self):
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv)
        assert isinstance(row, ConflictCandidateRow)

    def test_conflict_id_preserved(self):
        cid = _uuid()
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), cid, cv)
        assert row.conflict_id == cid

    def test_value_text_preserved(self):
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv)
        assert row.value_text == "2.5 kg"

    def test_value_text_from_normalized(self):
        cv = ConflictValue(
            value="2.5 kg",
            normalized_value="2.5",
            evidence_source_url="https://a.com",
            confidence=0.8,
        )
        row = map_conflict_candidate(_uuid(), _uuid(), cv)
        assert row.value_text == "2.5"

    def test_confidence_preserved(self):
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv)
        assert row.confidence == 0.8

    def test_is_selected_default_false(self):
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv)
        assert row.is_selected is False

    def test_is_selected_override(self):
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv, is_selected=True)
        assert row.is_selected is True

    def test_evidence_id_optional(self):
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv)
        assert row.evidence_id is None

    def test_evidence_id_preserved(self):
        eid = _uuid()
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv, evidence_id=eid)
        assert row.evidence_id == eid


# ---------------------------------------------------------------------------
# 9. Report mapping
# ---------------------------------------------------------------------------

class TestReportMapping:
    def test_returns_report_row(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert isinstance(row, ReportRow)

    def test_ids_preserved(self):
        rid, pid, prid = _uuid(), _uuid(), _uuid()
        row = map_report_row(rid, pid, prid)
        assert row.id == rid
        assert row.project_id == pid
        assert row.product_id == prid

    def test_report_type_default(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert row.report_type == DBReportType.COMPLIANCE

    def test_status_default_pending(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert row.status == DBReportStatus.PENDING

    def test_report_format_json(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert row.report_format == DBReportFormat.JSON

    def test_storage_path_none_by_default(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert row.storage_path is None

    def test_file_size_none_by_default(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert row.file_size is None

    def test_job_id_optional(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert row.job_id is None

    def test_job_id_preserved(self):
        jid = _uuid()
        row = map_report_row(_uuid(), _uuid(), _uuid(), job_id=jid)
        assert row.job_id == jid


# ---------------------------------------------------------------------------
# 10. Result summary mapping
# ---------------------------------------------------------------------------

class TestResultSummary:
    def test_returns_dict(self):
        s = build_result_summary()
        assert isinstance(s, dict)

    def test_default_zeroes(self):
        s = build_result_summary()
        assert s["total_attributes"] == 0
        assert s["valid_attributes"] == 0
        assert s["conflict_count"] == 0

    def test_values_preserved(self):
        s = build_result_summary(
            total_attributes=10,
            valid_attributes=7,
            invalid_attributes=3,
        )
        assert s["total_attributes"] == 10
        assert s["valid_attributes"] == 7
        assert s["invalid_attributes"] == 3

    def test_gaps_addressed_default_empty(self):
        s = build_result_summary()
        assert s["gaps_addressed"] == []

    def test_gaps_addressed_preserved(self):
        s = build_result_summary(gaps_addressed=["weight", "color"])
        assert s["gaps_addressed"] == ["weight", "color"]

    def test_gaps_remaining_preserved(self):
        s = build_result_summary(gaps_remaining=["dimensions"])
        assert s["gaps_remaining"] == ["dimensions"]

    def test_error_none_by_default(self):
        s = build_result_summary()
        assert "error" not in s

    def test_error_preserved(self):
        s = build_result_summary(error="timeout")
        assert s["error"] == "timeout"

    def test_total_feedback_rounds(self):
        s = build_result_summary(total_feedback_rounds=3)
        assert s["total_feedback_rounds"] == 3

    def test_evidence_source_count(self):
        s = build_result_summary(evidence_source_count=5)
        assert s["evidence_source_count"] == 5


# ---------------------------------------------------------------------------
# 11. Enum mapping correctness
# ---------------------------------------------------------------------------

class TestEnumMapping:
    def test_source_type_official(self):
        assert map_source_type("official") == DBSourceType.MANUFACTURER_WEBSITE

    def test_source_type_retailer(self):
        assert map_source_type("retailer") == DBSourceType.DISTRIBUTOR_WEBSITE

    def test_source_type_documentation(self):
        assert map_source_type("documentation") == DBSourceType.USER_MANUAL

    def test_source_type_other(self):
        assert map_source_type("other") == DBSourceType.AGGREGATOR

    def test_source_type_unknown(self):
        assert map_source_type("unknown_type") == DBSourceType.AGGREGATOR

    def test_source_type_none(self):
        assert map_source_type(None) == DBSourceType.AGGREGATOR

    def test_validation_status_valid(self):
        assert map_validation_status(ValidationStatus.VALID) == DBValidationStatus.PASSED

    def test_validation_status_invalid(self):
        assert map_validation_status(ValidationStatus.INVALID) == DBValidationStatus.FAILED

    def test_validation_status_warning(self):
        assert map_validation_status(ValidationStatus.WARNING) == DBValidationStatus.WARNING

    def test_conflict_type_conflict(self):
        assert map_conflict_type(ConflictType.CONFLICT) == DBConflictType.VALUE_MISMATCH

    def test_resolution_method_source_priority(self):
        assert map_resolution_method(ResolutionMethod.SOURCE_PRIORITY) == DBResolutionMethod.MANUFACTURER_PRIORITY

    def test_resolution_method_confidence(self):
        assert map_resolution_method(ResolutionMethod.CONFIDENCE) == DBResolutionMethod.HIGHEST_CONFIDENCE

    def test_resolution_method_llm(self):
        assert map_resolution_method(ResolutionMethod.LLM) == DBResolutionMethod.HIGHEST_CONFIDENCE

    def test_resolution_method_manual(self):
        assert map_resolution_method(ResolutionMethod.MANUAL) == DBResolutionMethod.MANUAL_OVERRIDE

    def test_attribute_validation_to_db_valid(self):
        assert map_attribute_validation_to_db_status(ValidationStatus.VALID) == DBAttributeStatus.VERIFIED

    def test_attribute_validation_to_db_invalid(self):
        assert map_attribute_validation_to_db_status(ValidationStatus.INVALID) == DBAttributeStatus.MISSING

    def test_attribute_validation_to_db_conflict(self):
        assert map_attribute_validation_to_db_status(
            ValidationStatus.VALID, has_conflict=True
        ) == DBAttributeStatus.CONFLICT

    def test_attribute_validation_to_db_warning(self):
        assert map_attribute_validation_to_db_status(ValidationStatus.WARNING) == DBAttributeStatus.UNVERIFIED


# ---------------------------------------------------------------------------
# 12. Determinism
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_product_mapping_deterministic(self):
        pid, proj = _uuid(), _uuid()
        ctx = _product_ctx()
        r1 = map_product_context(pid, proj, ctx)
        r2 = map_product_context(pid, proj, ctx)
        assert r1.model_dump() == r2.model_dump()

    def test_attribute_mapping_deterministic(self):
        aid, pid = _uuid(), _uuid()
        a = _attr()
        r1 = map_extracted_attribute(aid, pid, a)
        r2 = map_extracted_attribute(aid, pid, a)
        assert r1.model_dump() == r2.model_dump()

    def test_conflict_mapping_deterministic(self):
        cid, pid, aid = _uuid(), _uuid(), _uuid()
        c = _conflict()
        r1 = map_conflict(cid, pid, aid, c)
        r2 = map_conflict(cid, pid, aid, c)
        assert r1.model_dump() == r2.model_dump()

    def test_summary_deterministic(self):
        s1 = build_result_summary(total_attributes=5, valid_attributes=3)
        s2 = build_result_summary(total_attributes=5, valid_attributes=3)
        assert s1 == s2


# ---------------------------------------------------------------------------
# 13. No mutation
# ---------------------------------------------------------------------------

class TestNoMutation:
    def test_product_context_not_mutated(self):
        ctx = _product_ctx()
        original_name = ctx.product_name
        map_product_context(_uuid(), _uuid(), ctx)
        assert ctx.product_name == original_name

    def test_extracted_attribute_not_mutated(self):
        a = _attr()
        original_value = a.value
        map_extracted_attribute(_uuid(), _uuid(), a)
        assert a.value == original_value

    def test_conflict_not_mutated(self):
        c = _conflict()
        original_values_len = len(c.values)
        map_conflict(_uuid(), _uuid(), _uuid(), c)
        assert len(c.values) == original_values_len

    def test_candidate_source_not_mutated(self):
        cs = _candidate_source()
        original_url = cs.url
        map_candidate_source(_uuid(), cs)
        assert cs.url == original_url


# ---------------------------------------------------------------------------
# 14. JSON serialization
# ---------------------------------------------------------------------------

class TestJsonSerialization:
    def test_product_row_json(self):
        row = map_product_context(_uuid(), _uuid(), _product_ctx())
        dumped = row.model_dump(mode="json")
        serialized = json.dumps(dumped)
        assert isinstance(serialized, str)

    def test_job_row_json(self):
        row = map_job_row(_uuid(), _uuid(), _uuid())
        serialized = json.dumps(row.model_dump(mode="json"))
        assert isinstance(serialized, str)

    def test_attribute_row_json(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr())
        serialized = json.dumps(row.model_dump(mode="json"))
        assert isinstance(serialized, str)

    def test_conflict_row_json(self):
        row = map_conflict(_uuid(), _uuid(), _uuid(), _conflict())
        serialized = json.dumps(row.model_dump(mode="json"))
        assert isinstance(serialized, str)

    def test_candidate_row_json(self):
        cv = ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8)
        row = map_conflict_candidate(_uuid(), _uuid(), cv)
        serialized = json.dumps(row.model_dump(mode="json"))
        assert isinstance(serialized, str)

    def test_summary_json(self):
        s = build_result_summary(total_attributes=5)
        serialized = json.dumps(s)
        assert isinstance(serialized, str)

    def test_report_row_json(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        serialized = json.dumps(row.model_dump(mode="json"))
        assert isinstance(serialized, str)

    def test_source_row_json(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        serialized = json.dumps(row.model_dump(mode="json"))
        assert isinstance(serialized, str)


# ---------------------------------------------------------------------------
# 15. No fabricated values
# ---------------------------------------------------------------------------

class TestNoFabrication:
    def test_product_row_has_no_fake_id(self):
        pid = _uuid()
        row = map_product_context(pid, _uuid(), _product_ctx())
        assert row.id == pid

    def test_job_row_has_no_fake_timestamps(self):
        row = map_job_row(_uuid(), _uuid(), _uuid())
        assert row.started_at is None
        assert row.completed_at is None

    def test_report_row_has_no_s3_path(self):
        row = map_report_row(_uuid(), _uuid(), _uuid())
        assert row.storage_path is None

    def test_source_row_has_no_fake_hash(self):
        row = map_candidate_source(_uuid(), _candidate_source())
        assert row.content_hash is None

    def test_summary_has_no_extra_keys(self):
        s = build_result_summary()
        expected_keys = {
            "total_attributes", "valid_attributes", "invalid_attributes",
            "uncertain_attributes", "conflict_count", "resolved_conflict_count",
            "unresolved_conflict_count", "evidence_source_count",
            "gaps_addressed", "gaps_remaining", "total_feedback_rounds",
        }
        assert set(s.keys()) == expected_keys


# ---------------------------------------------------------------------------
# 16. Schema boundary compliance
# ---------------------------------------------------------------------------

class TestSchemaBoundary:
    def test_no_llm_import_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "ollama" not in source.lower()

    def test_no_firecrawl_import_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "firecrawl" not in source.lower()

    def test_no_database_import_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "supabase" not in source.lower()

    def test_no_langgraph_import_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "langgraph" not in source.lower()

    def test_no_langfuse_import_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "langfuse" not in source.lower()

    def test_no_async_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "async def" not in source
        assert "await " not in source

    def test_no_schema_modification_in_enums(self):
        import app.modules.product_intelligence.persistence.db_enums as mod
        source = open(mod.__file__).read()
        assert "CREATE TABLE" not in source
        assert "ALTER TABLE" not in source
        assert "DROP TABLE" not in source

    def test_no_engine_use_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "get_engine" not in source
        assert "AsyncEngine" not in source

    def test_no_session_use_in_mapper(self):
        import app.modules.product_intelligence.persistence.mapper as mod
        source = open(mod.__file__).read()
        assert "AsyncSession" not in source
        assert "get_session_factory" not in source


# ---------------------------------------------------------------------------
# 17. Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_empty_candidate_source_metadata(self):
        cs = _candidate_source(metadata={})
        row = map_candidate_source(_uuid(), cs)
        assert row.metadata == {}

    def test_attribute_with_zero_confidence(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(confidence=0.0))
        assert row.confidence == 0.0

    def test_attribute_with_max_confidence(self):
        row = map_extracted_attribute(_uuid(), _uuid(), _attr(confidence=1.0))
        assert row.confidence == 1.0

    def test_conflict_with_many_values(self):
        values = [
            ConflictValue(value=f"val_{i}", evidence_source_url=f"https://{i}.com", confidence=0.5 + i * 0.05)
            for i in range(5)
        ]
        c = AttributeConflict(
            attribute_name="test",
            conflict_type=ConflictType.CONFLICT,
            values=values,
        )
        row = map_conflict(_uuid(), _uuid(), _uuid(), c)
        assert "val_0" in row.description
        assert "val_4" in row.description

    def test_summary_with_all_fields(self):
        s = build_result_summary(
            total_attributes=10,
            valid_attributes=7,
            invalid_attributes=2,
            uncertain_attributes=1,
            conflict_count=3,
            resolved_conflict_count=2,
            unresolved_conflict_count=1,
            evidence_source_count=5,
            gaps_addressed=["weight"],
            gaps_remaining=["color"],
            total_feedback_rounds=2,
            error=None,
        )
        assert s["total_attributes"] == 10
        assert s["gaps_addressed"] == ["weight"]

    def test_source_type_enum_variant(self):
        row = map_candidate_source(
            _uuid(),
            _candidate_source(source_type="official"),
        )
        assert row.source_type == DBSourceType.MANUFACTURER_WEBSITE

    def test_resolution_method_none_returns_none(self):
        assert map_resolution_method(None) is None
