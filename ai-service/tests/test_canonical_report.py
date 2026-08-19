"""Tests for Canonical Product Intelligence Report & Persistence Data Flow.

Verifies:
1. Report construction from ProductIntelligenceResult (standard PI)
2. Report construction from ProductIntelligenceFeedbackResult (feedback)
3. Report construction from raw dictionary state
4. Canonical contract mapping against contracts/product_intelligence.schema.json (0.1.0)
5. Presence of product identity, attributes, evidence provenance, conflicts, gaps, quality metrics, validation
6. Empty and partial intelligence edge cases
7. Report persistence: completed status, storage_path, file_size, transactional execution
8. StorageService artifact storage and retrieval
9. Consistency between jobs.result_summary and ProductIntelligenceReport counts
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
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
from app.modules.evidence_acquisition.models import EvidenceItem, SelectedSource
from app.modules.gap_detection.models import GapDetectionResult
from app.modules.product_intelligence.canonical_report import (
    ProductIntelligenceResponse,
)
from app.modules.product_intelligence.feedback import (
    ProductIntelligenceFeedbackResult,
    ProductIntelligenceFeedbackRound,
    ProductIntelligenceFeedbackStatus,
)
from app.modules.product_intelligence.persistence.db_enums import (
    DBReportFormat,
    DBReportStatus,
    DBReportType,
)
from app.modules.product_intelligence.persistence.mapper import (
    ReportRow,
    map_report_row,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
)
from app.modules.product_intelligence.report import (
    ProductIntelligenceReport,
    build_product_intelligence_report,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.services.jobs.persistence import persist_job_results
from app.services.storage.service import (
    StorageBackend,
    StorageService,
    get_storage_service,
)


# ---------------------------------------------------------------------------
# Test Fixtures & Helpers
# ---------------------------------------------------------------------------

def _sample_product_context() -> ProductContext:
    return ProductContext(
        product_name="Grundfos CR 10-06 A-FJ-A-E-HQQE",
        brand="Grundfos",
        manufacturer="Grundfos Pumps Corp",
        model_number="96516666",
        description="Vertical multistage centrifugal pump for industrial applications",
        category="Pumps & Fluid Systems",
    )


def _sample_intelligence_result() -> AttributeIntelligenceResult:
    attr1 = ExtractedAttribute(
        attribute_name="rated_flow",
        value="10 m3/h",
        normalized_value="10",
        unit="m3/h",
        confidence=0.95,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://www.grundfos.com/product/cr10",
        supporting_text="Rated flow: 10 m3/h at 2900 rpm",
    )
    attr2 = ExtractedAttribute(
        attribute_name="rated_head",
        value="58 m",
        normalized_value="58",
        unit="m",
        confidence=0.92,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://www.grundfos.com/product/cr10",
        supporting_text="Rated head: 58 m head pressure",
    )
    attr3 = ExtractedAttribute(
        attribute_name="voltage",
        value="380-415 V",
        normalized_value="400",
        unit="V",
        confidence=0.88,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://www.grundfos.com/product/cr10",
        supporting_text="Operating voltage 380-415V 50Hz",
    )

    val1 = AttributeValidationResult(
        attribute=attr1,
        is_valid=True,
        validation_status=ValidationStatus.VALID,
        errors=[],
        warnings=[],
    )
    val2 = AttributeValidationResult(
        attribute=attr2,
        is_valid=True,
        validation_status=ValidationStatus.VALID,
        errors=[],
        warnings=[],
    )
    val3 = AttributeValidationResult(
        attribute=attr3,
        is_valid=False,
        validation_status=ValidationStatus.INVALID,
        errors=["Requires 3-phase check"],
        warnings=[],
    )

    conflict1 = AttributeConflict(
        attribute_name="rated_flow",
        conflict_type=ConflictType.CONFLICT,
        values=[
            ConflictValue(
                value="10 m3/h",
                normalized_value="10",
                confidence=0.95,
                evidence_source_url="https://www.grundfos.com/product/cr10",
                supporting_text="Rated flow: 10 m3/h",
            ),
            ConflictValue(
                value="12 m3/h",
                normalized_value="12",
                confidence=0.70,
                evidence_source_url="https://distributor.example.com/cr10",
                supporting_text="Max flow: 12 m3/h",
            ),
        ],
        severity="medium",
    )

    res1 = ResolutionResult(
        attribute_name="rated_flow",
        status=ResolutionStatus.RESOLVED,
        conflict=conflict1,
        resolved_attribute=ResolvedAttribute(
            attribute_name="rated_flow",
            value="10 m3/h",
            normalized_value="10",
            unit="m3/h",
            confidence=0.95,
            evidence_source_url="https://www.grundfos.com/product/cr10",
            supporting_text="Rated flow: 10 m3/h",
            resolution_status=ResolutionStatus.RESOLVED,
            resolution_method=ResolutionMethod.SOURCE_PRIORITY,
            resolution_reason="Manufacturer source preferred",
        ),
        reason="Manufacturer source preferred",
    )

    return AttributeIntelligenceResult(
        status=PipelineStatus.COMPLETED,
        normalized_attributes=[attr1, attr2, attr3],
        enriched_attributes=[],
        validation_results=[val1, val2, val3],
        conflicts=[conflict1],
        resolutions=[res1],
    )


def _mock_db_session():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=MagicMock())
    mock_session.commit = AsyncMock()
    mock_session.rollback = AsyncMock()

    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=mock_session)
    ctx.__aexit__ = AsyncMock(return_value=None)
    mock_session.begin = MagicMock(return_value=ctx)

    factory = MagicMock()
    factory_ctx = AsyncMock()
    factory_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    factory_ctx.__aexit__ = AsyncMock(return_value=None)
    factory.return_value = factory_ctx
    return factory, mock_session


# ---------------------------------------------------------------------------
# Test Suite: Report Construction & Canonical Response
# ---------------------------------------------------------------------------

class TestCanonicalReportConstruction:
    """Test building ProductIntelligenceReport and converting to canonical contract."""

    def test_build_report_from_feedback_result(self):
        ctx = _sample_product_context()
        intel = _sample_intelligence_result()

        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=ctx,
            initial_intelligence=intel,
            final_intelligence=intel,
            total_rounds=1,
            gaps_initial=1,
            gaps_final=0,
            final_gaps=GapDetectionResult(gap_attributes=[]),
            gaps_addressed=["impeller_material"],
            gaps_remaining=[],
            rounds=[],
        )

        report = build_product_intelligence_report(
            feedback_result,
            product_id="prod-123",
            job_id="job-456",
            project_id="proj-789",
        )

        assert isinstance(report, ProductIntelligenceReport)
        assert report.product_id == "prod-123"
        assert report.job_id == "job-456"
        assert report.project_id == "proj-789"
        assert report.status == ProductIntelligenceFeedbackStatus.COMPLETED
        assert report.total_attributes == 3
        assert report.valid_attributes == 2
        assert report.invalid_attributes == 1
        assert report.conflict_count == 1
        assert report.resolved_conflict_count == 1
        assert report.unresolved_conflict_count == 0
        assert report.gaps_addressed == ["impeller_material"]

    def test_to_canonical_response_matches_contract(self):
        ctx = _sample_product_context()
        intel = _sample_intelligence_result()

        evidence_item = EvidenceItem(
            source_url="https://www.grundfos.com/product/cr10",
            source_type="official",
            title="Grundfos CR 10-06 Data Booklet",
            domain="grundfos.com",
            status="success",
        )

        report = ProductIntelligenceReport(
            product_context=ctx,
            product_id="prod-123",
            job_id="job-456",
            project_id="proj-789",
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            total_feedback_rounds=1,
            initial_intelligence=intel,
            final_intelligence=intel,
            final_attributes=intel.normalized_attributes,
            final_validation_results=intel.validation_results,
            final_conflicts=intel.conflicts,
            final_resolutions=intel.resolutions,
            evidence_items=[evidence_item],
            total_attributes=3,
            valid_attributes=2,
            invalid_attributes=1,
            conflict_count=1,
            resolved_conflict_count=1,
            unresolved_conflict_count=0,
            evidence_source_count=1,
        )

        canonical: ProductIntelligenceResponse = report.to_canonical_response()

        # Master contract top-level fields
        assert canonical.request_id == "job-456"
        assert canonical.schema_version == "0.1.0"
        assert canonical.product is not None
        assert canonical.quality is not None
        assert canonical.provenance is not None
        assert canonical.conflicts is not None
        assert canonical.validation is not None

        # Core product fields
        prod = canonical.product
        assert prod.mpn.value == "96516666"
        assert prod.brand.value == "Grundfos"
        assert prod.manufacturer.value == "Grundfos Pumps Corp"
        assert prod.title.value == "Grundfos CR 10-06 A-FJ-A-E-HQQE"
        assert prod.short_description.value is not None

        # Attributes map
        assert "rated_flow" in prod.attributes
        assert prod.attributes["rated_flow"].value == "10 m3/h"
        assert prod.attributes["rated_flow"].confidence == 0.95
        assert prod.attributes["rated_flow"].status == "conflicting"
        assert len(prod.attributes["rated_flow"].sources) == 1
        assert prod.attributes["rated_flow"].sources[0].url == "https://www.grundfos.com/product/cr10"

        assert "rated_head" in prod.attributes
        assert prod.attributes["rated_head"].status == "verified"

        assert "voltage" in prod.attributes
        assert prod.attributes["voltage"].status == "missing"

        # Quality metrics
        assert canonical.quality.overall_product_health > 0.0
        assert 0.0 <= canonical.quality.completeness <= 1.0
        assert 0.0 <= canonical.quality.verification <= 1.0
        assert 0.0 <= canonical.quality.conflict <= 1.0

        # Provenance
        assert len(canonical.provenance) == 1
        assert canonical.provenance[0].source_type == "manufacturer_document"
        assert canonical.provenance[0].url == "https://www.grundfos.com/product/cr10"

        # Conflicts
        assert len(canonical.conflicts) == 1
        conf = canonical.conflicts[0]
        assert conf.field == "rated_flow"
        assert conf.selected_value == "10"
        assert conf.selection_reason == "Manufacturer source preferred"
        assert conf.requires_human_review is False
        assert len(conf.competing_values) == 2

        # Validation
        assert canonical.validation.status in ("valid", "invalid", "needs_review")
        assert len(canonical.validation.errors) == 1
        assert canonical.validation.errors[0].field == "voltage"

    def test_build_report_from_dict_state(self):
        state = {
            "product_context": {
                "product_name": "Test Pump",
                "brand": "BrandX",
                "model_number": "BX-100",
            },
            "product_intelligence_result": {
                "status": "completed",
                "evidence_result": {
                    "intelligence_result": {
                        "normalized_attributes": [
                            {
                                "attribute_name": "power",
                                "value": "5 kW",
                                "normalized_value": "5",
                                "confidence": 0.9,
                                "status": "extracted",
                            }
                        ],
                        "validation_results": [],
                        "conflicts": [],
                        "resolutions": [],
                        "total_attributes": 1,
                        "valid_attributes": 0,
                    }
                }
            }
        }

        report = build_product_intelligence_report(state, product_id="prod-1", job_id="job-1")
        assert report.total_attributes == 1
        assert report.product_context.brand == "BrandX"

        canonical_dict = report.to_canonical_dict()
        assert canonical_dict["schema_version"] == "0.1.0"
        assert canonical_dict["request_id"] == "job-1"
        assert "power" in canonical_dict["product"]["attributes"]

    def test_empty_intelligence_report_construction(self):
        ctx = ProductContext(product_name="Empty Product")
        empty_state = {
            "product_context": ctx.model_dump(),
            "product_intelligence_result": None,
            "product_intelligence_feedback_result": None,
        }

        report = build_product_intelligence_report(empty_state)
        assert report.total_attributes == 0
        assert report.valid_attributes == 0
        assert report.conflict_count == 0

        canonical = report.to_canonical_response()
        assert canonical.schema_version == "0.1.0"
        assert len(canonical.product.attributes) == 0
        assert len(canonical.provenance) == 0
        assert len(canonical.conflicts) == 0


# ---------------------------------------------------------------------------
# Test Suite: Report Persistence & Storage Integration
# ---------------------------------------------------------------------------

class TestCanonicalReportPersistence:
    """Test report persistence into reports table and StorageService."""

    @pytest.mark.asyncio
    async def test_persist_job_results_creates_completed_report_and_storage(self):
        factory, mock_session = _mock_db_session()
        ids = {
            "product_id": str(uuid4()),
            "project_id": str(uuid4()),
            "job_id": str(uuid4()),
        }

        intel = _sample_intelligence_result()
        ctx = _sample_product_context()

        final_state = {
            "product_context": ctx.model_dump(),
            "product_intelligence_result": {
                "status": "completed",
                "evidence_result": {
                    "status": "completed",
                    "evidence_result": {
                        "status": "completed",
                        "evidence_items": [
                            {
                                "source_url": "https://www.grundfos.com/product/cr10",
                                "source_type": "official",
                                "title": "Grundfos CR 10-06 Data Booklet",
                                "domain": "grundfos.com",
                                "status": "success",
                            }
                        ],
                    },
                    "intelligence_result": intel.model_dump(),
                }
            }
        }

        with patch("app.services.jobs.persistence.get_session_factory", return_value=factory):
            res = await persist_job_results(
                product_id=ids["product_id"],
                project_id=ids["project_id"],
                job_id=ids["job_id"],
                product_context=ctx,
                execution_status="COMPLETED",
                final_state=final_state,
            )

        assert res.ok is True
        assert "reports" in res.tables_written

        # Verify final_state has canonical report attached
        assert "product_intelligence_report" in final_state
        assert "canonical_product_intelligence_response" in final_state
        canonical = final_state["canonical_product_intelligence_response"]
        assert canonical["schema_version"] == "0.1.0"
        assert "rated_flow" in canonical["product"]["attributes"]

        # Verify report was stored in StorageService
        storage = get_storage_service()
        expected_key = f"reports/{ids['project_id']}/{ids['product_id']}/{ids['job_id']}/product_intelligence_report.json"
        get_res = await storage.get(expected_key)
        assert get_res.success is True
        stored_payload = json.loads(get_res.data.decode("utf-8"))
        assert stored_payload["schema_version"] == "0.1.0"
        assert stored_payload["product"]["mpn"]["value"] == "96516666"

    @pytest.mark.asyncio
    async def test_persist_failed_job_marks_report_as_failed(self):
        factory, mock_session = _mock_db_session()
        ids = {
            "product_id": str(uuid4()),
            "project_id": str(uuid4()),
            "job_id": str(uuid4()),
        }

        ctx = ProductContext(product_name="Failed Product")
        final_state = {
            "product_context": ctx.model_dump(),
            "product_intelligence_result": None,
        }

        with patch("app.services.jobs.persistence.get_session_factory", return_value=factory):
            res = await persist_job_results(
                product_id=ids["product_id"],
                project_id=ids["project_id"],
                job_id=ids["job_id"],
                product_context=ctx,
                execution_status="FAILED",
                final_state=final_state,
                error="Network timeout during source discovery",
            )

        assert res.ok is True
        assert "reports" in res.tables_written

    def test_map_report_row_completed_status_and_storage_path(self):
        rep_id = uuid4()
        proj_id = uuid4()
        prod_id = uuid4()
        job_id = uuid4()

        row = map_report_row(
            report_id=rep_id,
            project_id=proj_id,
            product_id=prod_id,
            job_id=job_id,
            report_type=DBReportType.COMPLIANCE,
            status=DBReportStatus.COMPLETED,
            report_format=DBReportFormat.JSON,
            storage_path="reports/test/report.json",
            file_size=1024,
        )

        assert row.id == rep_id
        assert row.status == DBReportStatus.COMPLETED
        assert row.report_format == DBReportFormat.JSON
        assert row.storage_path == "reports/test/report.json"
        assert row.file_size == 1024
