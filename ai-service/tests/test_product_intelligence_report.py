"""Focused tests for build_product_intelligence_report() (Step 9L).

Tests verify the final reporting contract constructed from the
bounded feedback workflow result.

No real LLM, Firecrawl, Supabase, Langfuse, or network calls are made.
"""
import json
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
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionResult,
    ResolutionStatus,
    ResolutionMethod,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    EvidenceItem,
    EvidenceItemStatus,
)
from app.modules.gap_detection.models import (
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)
from app.modules.product_intelligence.feedback import (
    ProductIntelligenceFeedbackResult,
    ProductIntelligenceFeedbackRound,
    ProductIntelligenceFeedbackStatus,
)
from app.modules.product_intelligence.report import (
    ProductIntelligenceReport,
    build_product_intelligence_report,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.modules.targeted_discovery.models import (
    TargetedDiscoveryResult,
    TargetedDiscoveryStatus,
)
from app.modules.targeted_reanalysis.pipeline import (
    TargetedReanalysisResult,
    TargetedReanalysisStatus,
)
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _product():
    return ProductContext(
        product_name="Widget Pro",
        brand="WidgetCorp",
        model_number="WP-2000",
        category="widgets",
    )


def _attr(name="weight", value="2.5 kg", confidence=0.85, status=ExtractionStatus.EXTRACTED):
    return ExtractedAttribute(
        attribute_name=name,
        value=value,
        confidence=confidence,
        status=status,
        evidence_source_url="https://example.com/1",
    )


def _validation(attr_name="weight", is_valid=True):
    return AttributeValidationResult(
        attribute=_attr(attr_name),
        is_valid=is_valid,
        validation_status=ValidationStatus.VALID if is_valid else ValidationStatus.INVALID,
    )


def _conflict(attr_name="weight"):
    return AttributeConflict(
        attribute_name=attr_name,
        conflict_type=ConflictType.CONFLICT,
        values=[
            ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8),
            ConflictValue(value="3.0 kg", evidence_source_url="https://b.com", confidence=0.7),
        ],
    )


def _resolution(attr_name="weight", status=ResolutionStatus.RESOLVED):
    resolved_attr = None
    if status == ResolutionStatus.RESOLVED:
        from app.modules.attribute_extraction.resolution import ResolvedAttribute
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


def _evidence_item(url="https://example.com/1"):
    return EvidenceItem(
        source_url=url,
        source_type="official",
        title="Product Page",
        domain="example.com",
        markdown="# Product\n\nWidget.",
        content_hash="abc123",
        status=EvidenceItemStatus.SUCCESS,
        http_status=200,
        content_length=20,
        acquired_at="2026-08-15T10:00:00+00:00",
        selection_rank=1,
        selection_reason="official source",
        search_provenance={"query": "test"},
        metadata={},
    )


def _intelligence(attrs=None, validations=None, conflicts=None, resolutions=None):
    attrs = attrs or []
    return AttributeIntelligenceResult(
        status=PipelineStatus.COMPLETED,
        attributes=attrs,
        normalized_attributes=attrs,
        enriched_attributes=[
            EnrichedAttribute(original=a, enrichment_status=EnrichmentStatus.PENDING)
            for a in attrs
        ],
        validation_results=validations or [
            AttributeValidationResult(
                attribute=a,
                is_valid=True,
                validation_status=ValidationStatus.VALID,
            )
            for a in attrs
        ] if attrs else [],
        conflicts=conflicts or [],
        resolutions=resolutions or [],
        total_attributes=len(attrs),
        valid_attributes=len(attrs),
        invalid_attributes=0,
        conflict_count=len(conflicts) if conflicts else 0,
        resolved_conflict_count=sum(
            1 for r in (resolutions or [])
            if r.status == ResolutionStatus.RESOLVED
        ),
        unresolved_conflict_count=sum(
            1 for r in (resolutions or [])
            if r.status == ResolutionStatus.UNRESOLVED
        ),
    )


def _gap_result(gaps=None):
    gaps = gaps or []
    return GapDetectionResult(
        gaps=gaps,
        total_expected=12,
        present_count=12 - len(gaps),
        missing_count=sum(1 for g in gaps if g.gap_type == GapType.MISSING),
        status=GapDetectionStatus.COMPLETED,
    )


def _feedback_result(
    status=ProductIntelligenceFeedbackStatus.COMPLETED,
    intelligence=None,
    gaps=None,
    rounds=None,
    error=None,
):
    intel = intelligence or _intelligence()
    gap_list = gaps or []
    return ProductIntelligenceFeedbackResult(
        status=status,
        product_context=_product(),
        initial_intelligence=intel,
        final_intelligence=intel,
        rounds=rounds or [
            ProductIntelligenceFeedbackRound(
                round_number=0,
                intelligence=intel,
                gap_result=_gap_result(gap_list),
                gaps_before=len(gap_list),
                gaps_addressed=[],
                gaps_remaining=[g.attribute_name for g in gap_list],
                new_gaps=[],
                progress_made=False,
                status="completed",
            )
        ],
        final_gaps=_gap_result(gap_list),
        total_rounds=0,
        gaps_initial=len(gap_list),
        gaps_final=len(gap_list),
        gaps_addressed=[],
        gaps_remaining=[g.attribute_name for g in gap_list],
        error=error,
    )


# ---------------------------------------------------------------------------
# 1. Basic report construction
# ---------------------------------------------------------------------------

class TestBasicConstruction:
    def test_returns_report_model(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert isinstance(report, ProductIntelligenceReport)

    def test_status_preserved(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert report.status == ProductIntelligenceFeedbackStatus.COMPLETED


# ---------------------------------------------------------------------------
# 2. Product context preservation
# ---------------------------------------------------------------------------

class TestProductContextPreserved:
    def test_product_name(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert report.product_context.product_name == "Widget Pro"

    def test_brand(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert report.product_context.brand == "WidgetCorp"


# ---------------------------------------------------------------------------
# 3. Identifier preservation
# ---------------------------------------------------------------------------

class TestIdentifierPreserved:
    def test_product_id(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result, product_id="p-1")
        assert report.product_id == "p-1"

    def test_job_id(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result, job_id="j-1")
        assert report.job_id == "j-1"

    def test_project_id(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result, project_id="proj-1")
        assert report.project_id == "proj-1"

    def test_identifiers_none_by_default(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert report.product_id is None
        assert report.job_id is None
        assert report.project_id is None


# ---------------------------------------------------------------------------
# 4. Final intelligence preservation
# ---------------------------------------------------------------------------

class TestFinalIntelligencePreserved:
    def test_final_intelligence_status(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert report.final_intelligence.status == PipelineStatus.COMPLETED

    def test_initial_intelligence_preserved(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert report.initial_intelligence.status == PipelineStatus.COMPLETED


# ---------------------------------------------------------------------------
# 5. Final attributes preservation
# ---------------------------------------------------------------------------

class TestFinalAttributesPreserved:
    def test_final_attributes_from_intelligence(self):
        attrs = [_attr("weight"), _attr("color")]
        result = _feedback_result(intelligence=_intelligence(attrs))
        report = build_product_intelligence_report(result)
        assert len(report.final_attributes) == 2
        assert report.final_attributes[0].attribute_name == "weight"
        assert report.final_attributes[1].attribute_name == "color"


# ---------------------------------------------------------------------------
# 6. Enriched attributes preservation
# ---------------------------------------------------------------------------

class TestEnrichedAttributesPreserved:
    def test_enriched_attributes_present(self):
        attrs = [_attr("weight")]
        result = _feedback_result(intelligence=_intelligence(attrs))
        report = build_product_intelligence_report(result)
        assert len(report.final_enriched_attributes) == 1
        assert report.final_enriched_attributes[0].original.attribute_name == "weight"


# ---------------------------------------------------------------------------
# 7. Validation results preservation
# ---------------------------------------------------------------------------

class TestValidationResultsPreserved:
    def test_validation_results_present(self):
        attrs = [_attr("weight")]
        validations = [_validation("weight", is_valid=True)]
        result = _feedback_result(
            intelligence=_intelligence(attrs, validations=validations)
        )
        report = build_product_intelligence_report(result)
        assert len(report.final_validation_results) == 1
        assert report.final_validation_results[0].is_valid is True


# ---------------------------------------------------------------------------
# 8. Conflicts preservation
# ---------------------------------------------------------------------------

class TestConflictsPreserved:
    def test_conflicts_present(self):
        attrs = [_attr("weight")]
        conflicts = [_conflict("weight")]
        result = _feedback_result(
            intelligence=_intelligence(attrs, conflicts=conflicts)
        )
        report = build_product_intelligence_report(result)
        assert len(report.final_conflicts) == 1
        assert report.final_conflicts[0].attribute_name == "weight"


# ---------------------------------------------------------------------------
# 9. Resolutions preservation
# ---------------------------------------------------------------------------

class TestResolutionsPreserved:
    def test_resolutions_present(self):
        attrs = [_attr("weight")]
        resolutions = [_resolution("weight")]
        result = _feedback_result(
            intelligence=_intelligence(attrs, resolutions=resolutions)
        )
        report = build_product_intelligence_report(result)
        assert len(report.final_resolutions) == 1
        assert report.final_resolutions[0].attribute_name == "weight"


# ---------------------------------------------------------------------------
# 10. Evidence preservation
# ---------------------------------------------------------------------------

class TestEvidencePreserved:
    def test_evidence_from_reanalysis(self):
        evidence = _evidence_item("https://targeted.com/1")
        reanalysis = TargetedReanalysisResult(
            status=TargetedReanalysisStatus.COMPLETED,
            existing_intelligence=_intelligence(),
            additional_evidence_result=EvidenceAttributePipelineResult(
                status=EvidenceAttributePipelineStatus.COMPLETED,
                evidence_result=EvidenceAcquisitionResult(
                    status=EvidenceAcquisitionStatus.COMPLETED,
                    evidence_items=[evidence],
                ),
            ),
        )
        rnd = ProductIntelligenceFeedbackRound(
            round_number=1,
            intelligence=_intelligence(),
            gap_result=_gap_result(),
            targeted_reanalysis=reanalysis,
            gaps_before=1,
            gaps_addressed=["weight"],
            gaps_remaining=[],
            new_gaps=[],
            progress_made=True,
            status="completed",
        )
        result = _feedback_result(rounds=[
            ProductIntelligenceFeedbackRound(
                round_number=0,
                intelligence=_intelligence(),
                gap_result=_gap_result([Gap(
                    attribute_name="weight",
                    gap_type=GapType.MISSING,
                    severity=GapSeverity.REQUIRED,
                    reason="missing",
                )]),
                gaps_before=1,
                gaps_addressed=[],
                gaps_remaining=["weight"],
                new_gaps=[],
                progress_made=False,
                status="completed",
            ),
            rnd,
        ])
        report = build_product_intelligence_report(result)
        assert len(report.evidence_items) == 1
        assert report.evidence_items[0].source_url == "https://targeted.com/1"


# ---------------------------------------------------------------------------
# 11. Selected sources preservation
# ---------------------------------------------------------------------------

class TestSelectedSourcesPreserved:
    def test_sources_from_discovery(self):
        discovery = TargetedDiscoveryResult(
            status=TargetedDiscoveryStatus.COMPLETED,
            selected_candidates=[
                CandidateSource(
                    url="https://discovered.com/1",
                    source_type="official",
                    title="Specs",
                    domain="discovered.com",
                    relevance_score=0.9,
                ).model_dump(),
            ],
        )
        rnd = ProductIntelligenceFeedbackRound(
            round_number=1,
            intelligence=_intelligence(),
            gap_result=_gap_result(),
            targeted_discovery=discovery,
            gaps_before=1,
            gaps_addressed=["weight"],
            gaps_remaining=[],
            new_gaps=[],
            progress_made=True,
            status="completed",
        )
        result = _feedback_result(rounds=[
            ProductIntelligenceFeedbackRound(
                round_number=0,
                intelligence=_intelligence(),
                gap_result=_gap_result([Gap(
                    attribute_name="weight",
                    gap_type=GapType.MISSING,
                    severity=GapSeverity.REQUIRED,
                    reason="missing",
                )]),
                gaps_before=1,
                gaps_addressed=[],
                gaps_remaining=["weight"],
                new_gaps=[],
                progress_made=False,
                status="completed",
            ),
            rnd,
        ])
        report = build_product_intelligence_report(result)
        assert len(report.selected_sources) == 1
        assert report.selected_sources[0].url == "https://discovered.com/1"


# ---------------------------------------------------------------------------
# 12. Gap analysis preservation
# ---------------------------------------------------------------------------

class TestGapAnalysisPreserved:
    def test_final_gaps_preserved(self):
        gap = Gap(
            attribute_name="weight",
            gap_type=GapType.MISSING,
            severity=GapSeverity.REQUIRED,
            reason="missing",
        )
        result = _feedback_result(gaps=[gap])
        report = build_product_intelligence_report(result)
        assert len(report.final_gaps.gaps) == 1
        assert report.final_gaps.gaps[0].attribute_name == "weight"

    def test_gaps_addressed(self):
        result = _feedback_result()
        result.gaps_addressed = ["weight", "color"]
        report = build_product_intelligence_report(result)
        assert report.gaps_addressed == ["weight", "color"]

    def test_gaps_remaining(self):
        result = _feedback_result()
        result.gaps_remaining = ["dimensions"]
        report = build_product_intelligence_report(result)
        assert report.gaps_remaining == ["dimensions"]


# ---------------------------------------------------------------------------
# 13. Count derivation
# ---------------------------------------------------------------------------

class TestCountDerivation:
    def test_total_attributes(self):
        attrs = [_attr("weight"), _attr("color")]
        result = _feedback_result(intelligence=_intelligence(attrs))
        report = build_product_intelligence_report(result)
        assert report.total_attributes == 2

    def test_valid_attributes(self):
        attrs = [_attr("weight")]
        validations = [_validation("weight", is_valid=True)]
        result = _feedback_result(
            intelligence=_intelligence(attrs, validations=validations)
        )
        report = build_product_intelligence_report(result)
        assert report.valid_attributes == 1
        assert report.invalid_attributes == 0

    def test_conflict_count(self):
        attrs = [_attr("weight")]
        conflicts = [_conflict("weight")]
        result = _feedback_result(
            intelligence=_intelligence(attrs, conflicts=conflicts)
        )
        report = build_product_intelligence_report(result)
        assert report.conflict_count == 1

    def test_resolved_count(self):
        attrs = [_attr("weight")]
        resolutions = [_resolution("weight", ResolutionStatus.RESOLVED)]
        result = _feedback_result(
            intelligence=_intelligence(attrs, resolutions=resolutions)
        )
        report = build_product_intelligence_report(result)
        assert report.resolved_conflict_count == 1
        assert report.unresolved_conflict_count == 0

    def test_unresolved_count(self):
        attrs = [_attr("weight")]
        resolutions = [_resolution("weight", ResolutionStatus.UNRESOLVED)]
        result = _feedback_result(
            intelligence=_intelligence(attrs, resolutions=resolutions)
        )
        report = build_product_intelligence_report(result)
        assert report.unresolved_conflict_count == 1
        assert report.resolved_conflict_count == 0


# ---------------------------------------------------------------------------
# 14. Uncertain attribute count
# ---------------------------------------------------------------------------

class TestUncertainCount:
    def test_uncertain_attributes_counted(self):
        attrs = [_attr("weight", status=ExtractionStatus.UNCERTAIN)]
        result = _feedback_result(intelligence=_intelligence(attrs))
        report = build_product_intelligence_report(result)
        assert report.uncertain_attributes == 1


# ---------------------------------------------------------------------------
# 15. Evidence source count
# ---------------------------------------------------------------------------

class TestEvidenceSourceCount:
    def test_unique_source_urls(self):
        evidence = [
            _evidence_item("https://a.com/1"),
            _evidence_item("https://a.com/1"),  # duplicate
            _evidence_item("https://b.com/1"),
        ]
        reanalysis = TargetedReanalysisResult(
            status=TargetedReanalysisStatus.COMPLETED,
            existing_intelligence=_intelligence(),
            additional_evidence_result=EvidenceAttributePipelineResult(
                status=EvidenceAttributePipelineStatus.COMPLETED,
                evidence_result=EvidenceAcquisitionResult(
                    status=EvidenceAcquisitionStatus.COMPLETED,
                    evidence_items=evidence,
                ),
            ),
        )
        rnd = ProductIntelligenceFeedbackRound(
            round_number=1,
            intelligence=_intelligence(),
            gap_result=_gap_result(),
            targeted_reanalysis=reanalysis,
            gaps_before=1,
            gaps_addressed=["weight"],
            gaps_remaining=[],
            new_gaps=[],
            progress_made=True,
            status="completed",
        )
        result = _feedback_result(rounds=[
            ProductIntelligenceFeedbackRound(
                round_number=0,
                intelligence=_intelligence(),
                gap_result=_gap_result([Gap(
                    attribute_name="weight",
                    gap_type=GapType.MISSING,
                    severity=GapSeverity.REQUIRED,
                    reason="missing",
                )]),
                gaps_before=1,
                gaps_addressed=[],
                gaps_remaining=["weight"],
                new_gaps=[],
                progress_made=False,
                status="completed",
            ),
            rnd,
        ])
        report = build_product_intelligence_report(result)
        assert report.evidence_source_count == 2


# ---------------------------------------------------------------------------
# 16. Feedback round history preservation
# ---------------------------------------------------------------------------

class TestRoundHistoryPreserved:
    def test_rounds_preserved(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert len(report.rounds) == 1
        assert report.rounds[0].round_number == 0

    def test_total_feedback_rounds(self):
        result = _feedback_result()
        result.total_rounds = 2
        report = build_product_intelligence_report(result)
        assert report.total_feedback_rounds == 2


# ---------------------------------------------------------------------------
# 17. Status preservation
# ---------------------------------------------------------------------------

class TestStatusPreservation:
    def test_completed_status(self):
        result = _feedback_result(status=ProductIntelligenceFeedbackStatus.COMPLETED)
        report = build_product_intelligence_report(result)
        assert report.status == ProductIntelligenceFeedbackStatus.COMPLETED

    def test_partial_status(self):
        result = _feedback_result(status=ProductIntelligenceFeedbackStatus.PARTIAL)
        report = build_product_intelligence_report(result)
        assert report.status == ProductIntelligenceFeedbackStatus.PARTIAL

    def test_failed_status(self):
        result = _feedback_result(
            status=ProductIntelligenceFeedbackStatus.FAILED,
            error="PI timeout",
        )
        report = build_product_intelligence_report(result)
        assert report.status == ProductIntelligenceFeedbackStatus.FAILED
        assert report.error == "PI timeout"


# ---------------------------------------------------------------------------
# 18. Error preservation
# ---------------------------------------------------------------------------

class TestErrorPreserved:
    def test_error_none_on_success(self):
        result = _feedback_result()
        report = build_product_intelligence_report(result)
        assert report.error is None

    def test_error_preserved_on_failure(self):
        result = _feedback_result(
            status=ProductIntelligenceFeedbackStatus.FAILED,
            error="Something went wrong",
        )
        report = build_product_intelligence_report(result)
        assert report.error == "Something went wrong"


# ---------------------------------------------------------------------------
# 19. Deterministic repeated execution
# ---------------------------------------------------------------------------

class TestDeterminism:
    def test_same_input_same_output(self):
        result = _feedback_result(intelligence=_intelligence([_attr("weight")]))
        r1 = build_product_intelligence_report(result)
        r2 = build_product_intelligence_report(result)
        assert r1.status == r2.status
        assert r1.total_attributes == r2.total_attributes
        assert r1.gaps_addressed == r2.gaps_addressed
        assert r1.error == r2.error


# ---------------------------------------------------------------------------
# 20. No mutation
# ---------------------------------------------------------------------------

class TestNoMutation:
    def test_feedback_result_not_mutated(self):
        attrs = [_attr("weight")]
        result = _feedback_result(intelligence=_intelligence(attrs))
        original_status = result.status
        original_rounds = len(result.rounds)
        build_product_intelligence_report(result)
        assert result.status == original_status
        assert len(result.rounds) == original_rounds

    def test_final_intelligence_not_mutated(self):
        attrs = [_attr("weight")]
        result = _feedback_result(intelligence=_intelligence(attrs))
        original_count = len(result.final_intelligence.normalized_attributes)
        build_product_intelligence_report(result)
        assert len(result.final_intelligence.normalized_attributes) == original_count


# ---------------------------------------------------------------------------
# 21. JSON serialization
# ---------------------------------------------------------------------------

class TestJsonSerialization:
    def test_model_dump_succeeds(self):
        result = _feedback_result(intelligence=_intelligence([_attr("weight")]))
        report = build_product_intelligence_report(result)
        dumped = report.model_dump()
        assert isinstance(dumped, dict)

    def test_json_dumps_succeeds(self):
        result = _feedback_result(intelligence=_intelligence([_attr("weight")]))
        report = build_product_intelligence_report(result)
        serialized = json.dumps(report.model_dump())
        assert isinstance(serialized, str)

    def test_json_round_trip(self):
        result = _feedback_result(intelligence=_intelligence([_attr("weight")]))
        report = build_product_intelligence_report(result)
        serialized = json.dumps(report.model_dump())
        deserialized = json.loads(serialized)
        assert deserialized["status"] == "completed"
        assert deserialized["total_attributes"] == 1

    def test_model_dump_json_succeeds(self):
        result = _feedback_result(intelligence=_intelligence([_attr("weight")]))
        report = build_product_intelligence_report(result)
        json_str = report.model_dump_json()
        assert isinstance(json_str, str)

    def test_model_validate_json_succeeds(self):
        result = _feedback_result(intelligence=_intelligence([_attr("weight")]))
        report = build_product_intelligence_report(result)
        json_str = report.model_dump_json()
        restored = ProductIntelligenceReport.model_validate_json(json_str)
        assert restored.status == report.status
        assert restored.total_attributes == report.total_attributes


# ---------------------------------------------------------------------------
# 22. Empty intelligence
# ---------------------------------------------------------------------------

class TestEmptyIntelligence:
    def test_empty_attributes(self):
        result = _feedback_result(intelligence=_intelligence())
        report = build_product_intelligence_report(result)
        assert report.total_attributes == 0
        assert report.final_attributes == []


# ---------------------------------------------------------------------------
# 23. Partial result
# ---------------------------------------------------------------------------

class TestPartialResult:
    def test_partial_status_preserved(self):
        result = _feedback_result(status=ProductIntelligenceFeedbackStatus.PARTIAL)
        report = build_product_intelligence_report(result)
        assert report.status == ProductIntelligenceFeedbackStatus.PARTIAL


# ---------------------------------------------------------------------------
# 24. Failed result
# ---------------------------------------------------------------------------

class TestFailedResult:
    def test_failed_preserves_error(self):
        result = _feedback_result(
            status=ProductIntelligenceFeedbackStatus.FAILED,
            error="timeout",
        )
        report = build_product_intelligence_report(result)
        assert report.status == ProductIntelligenceFeedbackStatus.FAILED
        assert report.error == "timeout"


# ---------------------------------------------------------------------------
# 25. No fabricated values
# ---------------------------------------------------------------------------

class TestNoFabrication:
    def test_counts_match_actual_data(self):
        attrs = [_attr("weight"), _attr("color"), _attr("material")]
        validations = [
            _validation("weight", True),
            _validation("color", True),
            _validation("material", False),
        ]
        result = _feedback_result(
            intelligence=_intelligence(attrs, validations=validations)
        )
        report = build_product_intelligence_report(result)
        assert report.total_attributes == 3
        assert report.valid_attributes == 2
        assert report.invalid_attributes == 1


# ---------------------------------------------------------------------------
# 26. No direct LLM/Firecrawl/database/LangGraph/Langfuse
# ---------------------------------------------------------------------------

class TestNoExternalCalls:
    def test_no_llm_import(self):
        import app.modules.product_intelligence.report as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "ollama" not in imp.lower()

    def test_no_firecrawl_import(self):
        import app.modules.product_intelligence.report as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "firecrawl" not in imp.lower()

    def test_no_database_import(self):
        import app.modules.product_intelligence.report as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "supabase" not in imp.lower()

    def test_no_langgraph_import(self):
        import app.modules.product_intelligence.report as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "langgraph" not in imp.lower()

    def test_no_langfuse_import(self):
        import app.modules.product_intelligence.report as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "langfuse" not in imp.lower()


# ---------------------------------------------------------------------------
# 27. No new intelligence logic
# ---------------------------------------------------------------------------

class TestNoNewIntelligence:
    def test_no_resolution_logic(self):
        import app.modules.product_intelligence.report as mod
        source = open(mod.__file__).read()
        assert "resolve_conflict" not in source
        assert "resolve" not in source.lower().split("resolution")[0]

    def test_no_gap_detection_logic(self):
        import app.modules.product_intelligence.report as mod
        source = open(mod.__file__).read()
        assert "detect_attribute_gaps" not in source

    def test_no_extraction_logic(self):
        import app.modules.product_intelligence.report as mod
        source = open(mod.__file__).read()
        assert "extract_attributes" not in source


# ---------------------------------------------------------------------------
# 28. Provenance preservation
# ---------------------------------------------------------------------------

class TestProvenancePreservation:
    def test_attribute_source_url_preserved(self):
        attr = _attr("weight")
        attr.evidence_source_url = "https://provenance.com/1"
        result = _feedback_result(intelligence=_intelligence([attr]))
        report = build_product_intelligence_report(result)
        assert report.final_attributes[0].evidence_source_url == "https://provenance.com/1"

    def test_conflict_values_preserved(self):
        attrs = [_attr("weight")]
        conflicts = [_conflict("weight")]
        result = _feedback_result(
            intelligence=_intelligence(attrs, conflicts=conflicts)
        )
        report = build_product_intelligence_report(result)
        assert len(report.final_conflicts[0].values) == 2
        assert report.final_conflicts[0].values[0].evidence_source_url == "https://a.com"
        assert report.final_conflicts[0].values[1].evidence_source_url == "https://b.com"


# ---------------------------------------------------------------------------
# 29. Initial gaps from first round
# ---------------------------------------------------------------------------

class TestInitialGapsFromFirstRound:
    def test_initial_gaps_from_round_zero(self):
        gap = Gap(
            attribute_name="weight",
            gap_type=GapType.MISSING,
            severity=GapSeverity.REQUIRED,
            reason="missing",
        )
        result = _feedback_result(gaps=[gap])
        report = build_product_intelligence_report(result)
        assert len(report.initial_gaps.gaps) == 1
        assert report.initial_gaps.gaps[0].attribute_name == "weight"

    def test_initial_gaps_empty_when_no_rounds(self):
        result = _feedback_result()
        result.rounds = []
        report = build_product_intelligence_report(result)
        assert len(report.initial_gaps.gaps) == 0
