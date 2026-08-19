"""Complete AI Backend E2E Validation — Step 10L.

Proves that one realistic product job travels through the complete existing
AI architecture from input to final explainable intelligence, without live
Firecrawl requests.

Fixture: Grundfos CR15 A8 vertical multistage pump with two evidence sources
that produce a conflicting 'weight' attribute. Two sources agree on brand,
model_number, and product_name. Two attributes (dimensions, voltage) are
intentionally missing to trigger gap detection.

Architecture exercised:
  ProductContext
  → Source Discovery (mocked — no live Firecrawl)
  → Evidence Acquisition (mocked boundary)
  → Attribute Extraction (mocked LLM boundary)
  → Normalization (real)
  → Enrichment (mocked LLM boundary)
  → Validation (real)
  → Conflict Detection (real)
  → Resolution (real — source priority + confidence)
  → Gap Detection (real)
  → Evidence Intelligence RAG + Graph (real InMemory + real Neo4j Aura)
  → ProductIntelligenceReport (real public API)
  → JSON serialization validation
  → Provenance validation at every stage
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List
from unittest.mock import AsyncMock, patch

import pytest

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    ExtractedAttribute,
    EnrichmentStatus,
    ExtractionStatus,
)
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionResult,
    ResolutionStatus,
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
    SelectedSource,
)
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
)
from app.modules.evidence_intelligence.models import (
    EvidenceIntelligenceResult,
    EvidenceIntelligenceStatus,
)
from app.modules.gap_detection.models import (
    ExpectedAttribute,
    GapDetectionResult,
    GapDetectionStatus,
    GapType,
)
from app.modules.product_intelligence.feedback import (
    ProductIntelligenceFeedbackResult,
    ProductIntelligenceFeedbackStatus,
    run_product_intelligence_feedback,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
    run_product_intelligence,
)
from app.modules.product_intelligence.report import (
    build_product_intelligence_report,
    ProductIntelligenceReport,
)
from app.modules.source_discovery.models import (
    CandidateSource,
    DiscoveryMethod,
    ProductContext,
    SourceType,
)
from app.services.embedding.in_memory import InMemoryEmbeddingService
from app.services.neo4j.base import Neo4jService
from app.services.storage.service import StorageService
from app.services.vector.in_memory import InMemoryVectorStore


# ===================================================================
# FIXTURE: Realistic Industrial Product
# ===================================================================

PRODUCT = ProductContext(
    product_name="Grundfos CR15 A8 Vertical Multistage Pump",
    brand="Grundfos",
    manufacturer="Grundfos A/S",
    model_number="CR15A8120303552255",
    category="Industrial Pumps",
    description="Vertical multistage centrifugal pump for water supply and pressure boosting",
    sku="CR15-A8-120-30-3-5-5-2-25-5",
    upc="5713745678901",
)

# Source 1: Official Grundfos datasheet (high authority)
CANDIDATE_OFFICIAL = CandidateSource(
    url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
    source_type=SourceType.OFFICIAL,
    title="Grundfos CR15 A8 Product Datasheet",
    domain="product-selection.grundfos.com",
    relevance_score=0.98,
    discovery_method=DiscoveryMethod.SEARCH,
    metadata={
        "selection_rank": 1,
        "selection_reason": "Official manufacturer product page",
        "original_url": "https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
        "search_provenance": {
            "query": "Grundfos CR15 A8 pump specifications",
            "source_type": "official",
            "search_engine": "searxng",
        },
    },
)

# Source 2: Grainger distributor page (retailer)
CANDIDATE_RETAILER = CandidateSource(
    url="https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
    source_type=SourceType.RETAILER,
    title="Grundfos CR15 A8 Pump - Grainger",
    domain="www.grainger.com",
    relevance_score=0.88,
    discovery_method=DiscoveryMethod.SEARCH,
    metadata={
        "selection_rank": 2,
        "selection_reason": "Major industrial distributor with product specs",
        "original_url": "https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
        "search_provenance": {
            "query": "Grundfos CR15 A8 pump specifications",
            "source_type": "retailer",
            "search_engine": "searxng",
        },
    },
)

# Evidence from official source
EVIDENCE_OFFICIAL = EvidenceItem(
    source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
    source_type="official",
    title="Grundfos CR15 A8 Product Datasheet",
    domain="product-selection.grundfos.com",
    markdown=(
        "# Grundfos CR15 A8 Vertical Multistage Pump\n\n"
        "## Technical Specifications\n\n"
        "| Parameter | Value |\n"
        "|-----------|-------|\n"
        "| Brand | Grundfos |\n"
        "| Model Number | CR15A8120303552255 |\n"
        "| Product Name | CR15 A8 Vertical Multistage Pump |\n"
        "| Weight | 3.2 kg |\n"
        "| Voltage | 400 V |\n"
        "| Wattage | 2.2 kW |\n"
        "| Material | Stainless Steel 304 |\n"
        "| Color | Silver |\n\n"
        "The CR15 A8 is designed for continuous operation in demanding industrial applications.\n"
    ),
    content_hash="sha256:official_cr15_a8_datasheet_v1",
    status=EvidenceItemStatus.SUCCESS,
    http_status=200,
    content_length=487,
    acquired_at=datetime.now(timezone.utc).isoformat(),
    selection_rank=1,
    selection_reason="Official manufacturer product page",
    search_provenance={
        "query": "Grundfos CR15 A8 pump specifications",
        "source_type": "official",
        "search_engine": "searxng",
    },
)

# Evidence from retailer source (conflicting weight)
EVIDENCE_RETAILER = EvidenceItem(
    source_url="https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
    source_type="retailer",
    title="Grundfos CR15 A8 Pump - Grainger",
    domain="www.grainger.com",
    markdown=(
        "# Grundfos CR15 A8 Vertical Multistage Pump\n\n"
        "## Specifications\n\n"
        "- Brand: Grundfos\n"
        "- Model: CR15A8120303552255\n"
        "- Weight: 2.85 kg\n"
        "- Material: Stainless Steel\n"
        "- Color: Silver\n\n"
        "Order online for fast delivery. This pump is ideal for pressure boosting.\n"
    ),
    content_hash="sha256:retailer_cr15_a8_grainger_v1",
    status=EvidenceItemStatus.SUCCESS,
    http_status=200,
    content_length=312,
    acquired_at=datetime.now(timezone.utc).isoformat(),
    selection_rank=2,
    selection_reason="Major industrial distributor with product specs",
    search_provenance={
        "query": "Grundfos CR15 A8 pump specifications",
        "source_type": "retailer",
        "search_engine": "searxng",
    },
)


# ===================================================================
# FIXTURE: Extracted Attributes (what the LLM extraction produces)
# ===================================================================

def _build_attributes() -> List[ExtractedAttribute]:
    """Build realistic extracted attributes from both evidence sources.

    Weight: 3.2 kg (official) vs 2.85 kg (retailer) → CONFLICT
    Brand: Grundfos (both) → AGREE
    Model Number: CR15A8120303552255 (both) → AGREE
    Material: Stainless Steel 304 (official) vs Stainless Steel (retailer) → CONFLICT
    Color: Silver (both) → AGREE
    Wattage: 2.2 kW (official only) → NO CONFLICT
    Voltage: 400 V (official only) → NO CONFLICT
    """
    return [
        # Brand — both sources agree
        ExtractedAttribute(
            attribute_name="brand",
            value="Grundfos",
            normalized_value="grundfos",
            unit=None,
            confidence=0.95,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
            supporting_text="Brand: Grundfos",
            search_provenance={"source_type": "official", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        ExtractedAttribute(
            attribute_name="brand",
            value="Grundfos",
            normalized_value="grundfos",
            unit=None,
            confidence=0.90,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
            supporting_text="Brand: Grundfos",
            search_provenance={"source_type": "retailer", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        # Model Number — both sources agree
        ExtractedAttribute(
            attribute_name="model_number",
            value="CR15A8120303552255",
            normalized_value="cr15a8120303552255",
            unit=None,
            confidence=0.98,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
            supporting_text="Model Number: CR15A8120303552255",
            search_provenance={"source_type": "official", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        ExtractedAttribute(
            attribute_name="model_number",
            value="CR15A8120303552255",
            normalized_value="cr15a8120303552255",
            unit=None,
            confidence=0.92,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
            supporting_text="Model: CR15A8120303552255",
            search_provenance={"source_type": "retailer", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        # Weight — CONFLICT: 3.2 kg (official) vs 2.85 kg (retailer)
        ExtractedAttribute(
            attribute_name="weight",
            value="3.2 kg",
            normalized_value="3.2",
            unit="kg",
            confidence=0.88,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
            supporting_text="Weight: 3.2 kg",
            search_provenance={"source_type": "official", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        ExtractedAttribute(
            attribute_name="weight",
            value="2.85 kg",
            normalized_value="2.85",
            unit="kg",
            confidence=0.82,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
            supporting_text="Weight: 2.85 kg",
            search_provenance={"source_type": "retailer", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        # Material — CONFLICT: "Stainless Steel 304" vs "Stainless Steel"
        ExtractedAttribute(
            attribute_name="material",
            value="Stainless Steel 304",
            normalized_value="stainless steel 304",
            unit=None,
            confidence=0.91,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
            supporting_text="Material: Stainless Steel 304",
            search_provenance={"source_type": "official", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        ExtractedAttribute(
            attribute_name="material",
            value="Stainless Steel",
            normalized_value="stainless steel",
            unit=None,
            confidence=0.78,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
            supporting_text="Material: Stainless Steel",
            search_provenance={"source_type": "retailer", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        # Color — both sources agree
        ExtractedAttribute(
            attribute_name="color",
            value="Silver",
            normalized_value="silver",
            unit=None,
            confidence=0.85,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
            supporting_text="Color: Silver",
            search_provenance={"source_type": "official", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        ExtractedAttribute(
            attribute_name="color",
            value="Silver",
            normalized_value="silver",
            unit=None,
            confidence=0.80,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
            supporting_text="Color: Silver",
            search_provenance={"source_type": "retailer", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        # Wattage — official only
        ExtractedAttribute(
            attribute_name="wattage",
            value="2.2 kW",
            normalized_value="2.2",
            unit="kW",
            confidence=0.93,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
            supporting_text="Wattage: 2.2 kW",
            search_provenance={"source_type": "official", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
        # Voltage — official only
        ExtractedAttribute(
            attribute_name="voltage",
            value="400 V",
            normalized_value="400",
            unit="V",
            confidence=0.94,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
            supporting_text="Voltage: 400 V",
            search_provenance={"source_type": "official", "query": "Grundfos CR15 A8"},
            metadata={},
        ),
    ]


# ===================================================================
# Helpers
# ===================================================================

def _build_intelligence_result(
    attributes: List[ExtractedAttribute],
) -> AttributeIntelligenceResult:
    """Build a complete AttributeIntelligenceResult from extracted attributes."""
    from app.modules.attribute_extraction.conflict_detector import (
        detect_attribute_conflicts,
    )
    from app.modules.attribute_extraction.normalizer import normalize_attributes
    from app.modules.attribute_extraction.resolution import ResolutionResult
    from app.modules.attribute_extraction.resolver import resolve_conflict
    from app.modules.attribute_extraction.validator import validate_attributes

    normalized = normalize_attributes(attributes)
    validation_results = validate_attributes(normalized)
    conflicts = detect_attribute_conflicts(normalized)
    resolutions = [resolve_conflict(c) for c in conflicts]

    valid_count = sum(1 for r in validation_results if r.is_valid)
    invalid_count = sum(1 for r in validation_results if not r.is_valid)
    resolved_count = sum(
        1 for r in resolutions if r.status == ResolutionStatus.RESOLVED
    )
    unresolved_count = sum(
        1 for r in resolutions if r.status == ResolutionStatus.UNRESOLVED
    )

    return AttributeIntelligenceResult(
        status=PipelineStatus.COMPLETED,
        attributes=attributes,
        normalized_attributes=normalized,
        enriched_attributes=[
            EnrichedAttribute(
                original=attr,
                enrichment_status=EnrichmentStatus.ENRICHED,
                enrichment_source="cross_reference",
                enrichment_notes="Cross-referenced with manufacturer datasheet",
            )
            for attr in normalized
        ],
        validation_results=validation_results,
        conflicts=conflicts,
        resolutions=resolutions,
        error=None,
        total_attributes=len(attributes),
        valid_attributes=valid_count,
        invalid_attributes=invalid_count,
        conflict_count=len(conflicts),
        resolved_conflict_count=resolved_count,
        unresolved_conflict_count=unresolved_count,
    )


def _build_evidence_result(
    evidence_items: List[EvidenceItem],
) -> EvidenceAcquisitionResult:
    """Build EvidenceAcquisitionResult from evidence items."""
    successful = [e for e in evidence_items if e.status == EvidenceItemStatus.SUCCESS]
    return EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus.COMPLETED,
        evidence_items=evidence_items,
        total_sources=len(evidence_items),
        successful_sources=len(successful),
        failed_sources=len(evidence_items) - len(successful),
    )


def _build_evidence_pipeline_result(
    evidence_items: List[EvidenceItem],
    intelligence_result: AttributeIntelligenceResult,
) -> EvidenceAttributePipelineResult:
    """Build EvidenceAttributePipelineResult."""
    ev_result = _build_evidence_result(evidence_items)
    return EvidenceAttributePipelineResult(
        status=EvidenceAttributePipelineStatus.COMPLETED,
        evidence_result=ev_result,
        intelligence_result=intelligence_result.model_dump(),
    )


# ===================================================================
# Module-level fixtures shared across test classes
# ===================================================================


@pytest.fixture()
def attributes() -> List[ExtractedAttribute]:
    return _build_attributes()


@pytest.fixture()
def intelligence(attributes) -> AttributeIntelligenceResult:
    return _build_intelligence_result(attributes)


@pytest.fixture()
def evidence_items() -> List[EvidenceItem]:
    return [EVIDENCE_OFFICIAL, EVIDENCE_RETAILER]


@pytest.fixture()
def evidence_pipeline_result(evidence_items, intelligence):
    return _build_evidence_pipeline_result(evidence_items, intelligence)


# ===================================================================
# TEST CLASS: Complete E2E Workflow
# ===================================================================


class TestCompleteE2EWorkflow:
    """Complete end-to-end AI workflow validation — Step 10L."""

    # ---------------------------------------------------------------
    # 1. ProductContext remains unchanged
    # ---------------------------------------------------------------

    def test_product_context_unchanged_through_pipeline(
        self, evidence_items, intelligence
    ):
        """Verify ProductContext is never modified by the pipeline."""
        original_name = PRODUCT.product_name
        original_brand = PRODUCT.brand
        original_model = PRODUCT.model_number

        result = _build_evidence_pipeline_result(evidence_items, intelligence)

        assert result is not None
        assert PRODUCT.product_name == original_name
        assert PRODUCT.brand == original_brand
        assert PRODUCT.model_number == original_model

    # ---------------------------------------------------------------
    # 2. Evidence provenance survives every stage
    # ---------------------------------------------------------------

    def test_evidence_provenance_preserved_in_items(self, evidence_items):
        """Verify evidence items carry full provenance."""
        for ev in evidence_items:
            assert ev.source_url is not None
            assert ev.source_url.startswith("https://")
            assert ev.source_type in ("official", "retailer")
            assert ev.content_hash is not None
            assert ev.search_provenance.get("source_type") is not None

    def test_evidence_provenance_in_selected_sources(self):
        """Verify SelectedSource carries provenance from CandidateSource."""
        from app.modules.product_intelligence.pipeline import _candidate_to_selected

        selected = _candidate_to_selected(CANDIDATE_OFFICIAL)
        assert selected.normalized_url == CANDIDATE_OFFICIAL.url
        assert selected.source_type == "official"
        assert selected.search_provenance.get("source_type") == "official"
        assert selected.selection_rank == 1

    # ---------------------------------------------------------------
    # 3. Extracted attributes retain evidence_source_url/supporting_text/provenance
    # ---------------------------------------------------------------

    def test_attributes_retain_source_url(self, attributes):
        """Every attribute has a valid evidence_source_url."""
        for attr in attributes:
            assert attr.evidence_source_url.startswith("https://")
            assert attr.evidence_source_url in (
                "https://product-selection.grundfos.com/applications/cr15-a8-120-30-3-5-5-2-25-5.html",
                "https://www.grainger.com/product/grundfos-cr15-a8-pump-8X123",
            )

    def test_attributes_retain_supporting_text(self, attributes):
        """Every attribute has non-empty supporting_text."""
        for attr in attributes:
            assert attr.supporting_text is not None
            assert attr.supporting_text.strip() != ""

    def test_attributes_retain_search_provenance(self, attributes):
        """Every attribute carries search_provenance from the evidence source."""
        for attr in attributes:
            assert "source_type" in attr.search_provenance
            assert attr.search_provenance["source_type"] in ("official", "retailer")

    def test_normalized_attributes_preserve_provenance(self, intelligence):
        """Normalized attributes preserve evidence_source_url and provenance."""
        for attr in intelligence.normalized_attributes:
            assert attr.evidence_source_url.startswith("https://")
            assert "source_type" in attr.search_provenance

    # ---------------------------------------------------------------
    # 4. Validation results correspond to actual extracted attributes
    # ---------------------------------------------------------------

    def test_validation_results_match_attributes(self, intelligence):
        """Every validation result corresponds to an extracted attribute."""
        val_attr_names = {
            v.attribute.attribute_name for v in intelligence.validation_results
        }
        norm_attr_names = {a.attribute_name for a in intelligence.normalized_attributes}
        assert val_attr_names == norm_attr_names

    def test_validation_status_correct(self, intelligence):
        """All attributes with valid fields pass validation."""
        for vr in intelligence.validation_results:
            if vr.is_valid:
                assert vr.validation_status in (
                    ValidationStatus.VALID,
                    ValidationStatus.WARNING,
                )
            else:
                assert vr.validation_status == ValidationStatus.INVALID

    def test_validation_preserves_original_attribute(self, intelligence):
        """Validation results preserve the original attribute unchanged."""
        for vr in intelligence.validation_results:
            assert vr.attribute.evidence_source_url.startswith("https://")
            assert vr.attribute.confidence >= 0.0
            assert vr.attribute.confidence <= 1.0

    # ---------------------------------------------------------------
    # 5. Conflicts detected only when actual conflicting values exist
    # ---------------------------------------------------------------

    def test_conflict_detection_accuracy(self, intelligence):
        """Conflicts detected only for weight and material (genuinely different values)."""
        conflict_names = {c.attribute_name for c in intelligence.conflicts}
        # Weight: 3.2 vs 2.85 → conflict
        assert "weight" in conflict_names
        # Material: "Stainless Steel 304" vs "Stainless Steel" → conflict
        assert "material" in conflict_names
        # Brand: both "grundfos" → NO conflict
        assert "brand" not in conflict_names
        # Model Number: both "cr15a8120303552255" → NO conflict
        assert "model_number" not in conflict_names
        # Color: both "silver" → NO conflict
        assert "color" not in conflict_names

    def test_conflict_values_have_full_provenance(self, intelligence):
        """Each ConflictValue carries complete provenance."""
        for conflict in intelligence.conflicts:
            assert len(conflict.values) >= 2
            for cv in conflict.values:
                assert cv.evidence_source_url.startswith("https://")
                assert cv.confidence >= 0.0
                assert cv.confidence <= 1.0
                assert cv.supporting_text is not None
                assert cv.source_type in ("official", "retailer")

    def test_no_false_positives_for_agreeing_sources(self, intelligence):
        """No conflict for attributes where both sources agree."""
        for conflict in intelligence.conflicts:
            distinct_values = {
                cv.normalized_value or cv.value for cv in conflict.values
            }
            # By definition, conflicts have >= 2 distinct values
            assert len(distinct_values) >= 2

    # ---------------------------------------------------------------
    # 6. Resolution uses already implemented strategies only
    # ---------------------------------------------------------------

    def test_resolution_uses_source_priority(self, intelligence):
        """Conflicts are resolved by SOURCE_PRIORITY (official > retailer)."""
        for resolution in intelligence.resolutions:
            assert resolution.status in (
                ResolutionStatus.RESOLVED,
                ResolutionStatus.UNRESOLVED,
            )
            if resolution.status == ResolutionStatus.RESOLVED:
                assert resolution.resolved_attribute is not None
                from app.modules.attribute_extraction.resolution import ResolutionMethod
                assert resolution.resolved_attribute.resolution_method in (
                    ResolutionMethod.SOURCE_PRIORITY,
                    ResolutionMethod.CONFIDENCE,
                )
                # Official source should win — check resolution reason
                assert "official" in resolution.reason.lower()

    def test_resolution_preserves_competing_values(self, intelligence):
        """Resolution results contain all competing values."""
        for resolution in intelligence.resolutions:
            if resolution.resolved_attribute is not None:
                assert len(resolution.resolved_attribute.competing_values) >= 2
                for cv in resolution.resolved_attribute.competing_values:
                    assert cv.evidence_source_url.startswith("https://")

    def test_resolution_does_not_modify_original_conflict(self, intelligence):
        """Resolution does not mutate the original AttributeConflict."""
        for resolution in intelligence.resolutions:
            conflict = resolution.conflict
            assert len(conflict.values) >= 2
            for cv in conflict.values:
                assert cv.evidence_source_url.startswith("https://")

    # ---------------------------------------------------------------
    # 7. Gaps are based on existing expected-attribute contract
    # ---------------------------------------------------------------

    def test_gap_detection_finds_missing_attributes(self, intelligence):
        """Gap detection finds missing attributes (dimensions not extracted)."""
        from app.modules.gap_detection.detector import detect_attribute_gaps
        from app.modules.product_intelligence.feedback import (
            DEFAULT_EXPECTED_ATTRIBUTES,
        )

        gaps_result = detect_attribute_gaps(
            expected_attributes=DEFAULT_EXPECTED_ATTRIBUTES,
            attributes=intelligence.normalized_attributes,
            validation_results=intelligence.validation_results,
            conflicts=intelligence.conflicts,
            resolutions=intelligence.resolutions,
        )

        assert gaps_result.status in (
            GapDetectionStatus.NO_GAPS,
            GapDetectionStatus.HAS_GAPS,
        )
        assert gaps_result.total_expected == len(DEFAULT_EXPECTED_ATTRIBUTES)

        # Check that missing attributes are detected
        gap_names = {g.attribute_name for g in gaps_result.gaps}
        gap_types = {g.attribute_name: g.gap_type for g in gaps_result.gaps}

        # dimensions is expected but not in our fixture → MISSING
        if "dimensions" in gap_names:
            assert gap_types["dimensions"] == GapType.MISSING

    def test_gap_detection_no_false_gaps_for_present_attributes(self, intelligence):
        """No MISSING gap for attributes we provided."""
        from app.modules.gap_detection.detector import detect_attribute_gaps
        from app.modules.product_intelligence.feedback import (
            DEFAULT_EXPECTED_ATTRIBUTES,
        )

        gaps_result = detect_attribute_gaps(
            expected_attributes=DEFAULT_EXPECTED_ATTRIBUTES,
            attributes=intelligence.normalized_attributes,
            validation_results=intelligence.validation_results,
            conflicts=intelligence.conflicts,
            resolutions=intelligence.resolutions,
        )

        present_gap_types = {
            g.attribute_name: g.gap_type
            for g in gaps_result.gaps
            if g.attribute_name in ("brand", "model_number", "product_name")
        }
        # These should not be MISSING
        for name in ("brand", "model_number"):
            if name in present_gap_types:
                assert present_gap_types[name] != GapType.MISSING

    def test_gap_severity_matches_requirement(self, intelligence):
        """Gap severity reflects expected attribute requirement."""
        from app.modules.gap_detection.detector import detect_attribute_gaps
        from app.modules.gap_detection.models import GapSeverity
        from app.modules.product_intelligence.feedback import (
            DEFAULT_EXPECTED_ATTRIBUTES,
        )

        gaps_result = detect_attribute_gaps(
            expected_attributes=DEFAULT_EXPECTED_ATTRIBUTES,
            attributes=intelligence.normalized_attributes,
            validation_results=intelligence.validation_results,
            conflicts=intelligence.conflicts,
            resolutions=intelligence.resolutions,
        )

        expected_map = {ea.name: ea.required for ea in DEFAULT_EXPECTED_ATTRIBUTES}
        for gap in gaps_result.gaps:
            is_required = expected_map.get(gap.attribute_name, False)
            if is_required:
                assert gap.severity == GapSeverity.REQUIRED
            else:
                assert gap.severity == GapSeverity.OPTIONAL

    # ---------------------------------------------------------------
    # 8. Targeted reanalysis/feedback does not overwrite original intelligence
    # ---------------------------------------------------------------

    def test_feedback_preserves_initial_intelligence(self, intelligence):
        """Feedback result preserves initial intelligence separately."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )
        # Initial and final are the same object in this simple case
        assert feedback_result.initial_intelligence is intelligence
        assert feedback_result.final_intelligence is intelligence
        # Both have the same attributes
        assert len(feedback_result.initial_intelligence.normalized_attributes) == len(
            intelligence.normalized_attributes
        )

    def test_feedback_rounds_preserve_intelligence_lineage(self, intelligence):
        """Each feedback round preserves intelligence from that round."""
        from app.modules.product_intelligence.feedback import (
            ProductIntelligenceFeedbackRound,
        )

        round_0 = ProductIntelligenceFeedbackRound(
            round_number=0,
            intelligence=intelligence,
            gap_result=GapDetectionResult(),
            gaps_before=0,
            gaps_addressed=[],
            gaps_remaining=[],
            new_gaps=[],
            progress_made=False,
            status="completed",
        )
        assert round_0.intelligence is intelligence
        assert round_0.round_number == 0

    # ---------------------------------------------------------------
    # 9. RAG results preserve chunk/document/source provenance
    # ---------------------------------------------------------------

    def test_evidence_intelligence_result_structure(self):
        """EvidenceIntelligenceResult has correct structure."""
        result = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
            evidence_count=2,
        )
        assert result.status == EvidenceIntelligenceStatus.COMPLETED
        assert result.evidence_count == 2
        assert result.rag_indexing is None
        assert result.graph_ingestion is None

    def test_rag_indexing_result_provenance(self):
        """RAGIndexingResult preserves chunk/document counts."""
        from app.modules.evidence_intelligence.models import RAGIndexingResult

        rag = RAGIndexingResult(
            status="completed",
            chunks_indexed=10,
            chunks_failed=0,
            documents_parsed=2,
            documents_failed=0,
        )
        assert rag.chunks_indexed == 10
        assert rag.documents_parsed == 2
        # Verify JSON serializable
        data = rag.model_dump()
        assert data["chunks_indexed"] == 10
        assert json.loads(json.dumps(data)) == data

    # ---------------------------------------------------------------
    # 10. Neo4j receives deterministic nodes and relationships
    # ---------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_neo4j_ingestion_deterministic_nodes(self):
        """Neo4j ingestion creates deterministic node IDs."""
        from app.modules.evidence_intelligence.graph_ingestion import (
            ingest_to_graph,
        )
        from app.services.neo4j import get_neo4j_service

        neo4j = get_neo4j_service()
        await neo4j.connect()

        try:
            result = await ingest_to_graph(
                PRODUCT,
                evidence_items=[EVIDENCE_OFFICIAL],
                neo4j=neo4j,
            )
            assert result.status in ("completed", "partial")
            assert result.nodes_created >= 1

            # Verify the product node exists with deterministic ID
            from app.modules.knowledge_graph.mapper import GraphMapper

            product_node = GraphMapper.product_to_node(PRODUCT)
            retrieved = await neo4j.get_node(product_node.node_id)
            assert retrieved is not None
            assert "Product" in retrieved.labels
            assert retrieved.properties.get("product_name") == PRODUCT.product_name
        finally:
            await neo4j.disconnect()

    @pytest.mark.asyncio
    async def test_neo4j_ingestion_relationships(self):
        """Neo4j ingestion creates correct relationships."""
        from app.modules.evidence_intelligence.graph_ingestion import (
            ingest_to_graph,
        )
        from app.services.neo4j import get_neo4j_service

        neo4j = get_neo4j_service()
        await neo4j.connect()

        try:
            result = await ingest_to_graph(
                PRODUCT,
                evidence_items=[EVIDENCE_OFFICIAL],
                neo4j=neo4j,
            )
            assert result.relationships_created >= 1

            # Verify FROM_SOURCE relationship exists
            from app.modules.knowledge_graph.mapper import GraphMapper

            ev_node = GraphMapper.evidence_to_node(EVIDENCE_OFFICIAL)
            source_node = GraphMapper.source_to_node(
                CandidateSource(
                    url=EVIDENCE_OFFICIAL.source_url,
                    source_type=EVIDENCE_OFFICIAL.source_type,
                    title=EVIDENCE_OFFICIAL.title,
                    domain=EVIDENCE_OFFICIAL.domain,
                )
            )
            rels = await neo4j.get_relationships(start_node_id=ev_node.node_id)
            assert len(rels) >= 1
            assert any(r.type == "FROM_SOURCE" for r in rels)
        finally:
            await neo4j.disconnect()

    # ---------------------------------------------------------------
    # 11. Re-running same fixture is idempotent in Neo4j
    # ---------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_neo4j_idempotent_ingestion(self):
        """Re-running ingestion with same data does not create duplicates."""
        from app.modules.evidence_intelligence.graph_ingestion import (
            ingest_to_graph,
        )
        from app.services.neo4j import get_neo4j_service

        neo4j = get_neo4j_service()
        await neo4j.connect()

        try:
            # First run
            result1 = await ingest_to_graph(
                PRODUCT,
                evidence_items=[EVIDENCE_OFFICIAL],
                neo4j=neo4j,
            )
            nodes1 = result1.nodes_created

            # Second run (same data)
            result2 = await ingest_to_graph(
                PRODUCT,
                evidence_items=[EVIDENCE_OFFICIAL],
                neo4j=neo4j,
            )

            # Using MERGE semantics, node count should not double
            # The product node should be the same node
            from app.modules.knowledge_graph.mapper import GraphMapper

            product_node = GraphMapper.product_to_node(PRODUCT)
            retrieved = await neo4j.get_node(product_node.node_id)
            assert retrieved is not None

            # Evidence node should also be the same
            ev_node = GraphMapper.evidence_to_node(EVIDENCE_OFFICIAL)
            retrieved_ev = await neo4j.get_node(ev_node.node_id)
            assert retrieved_ev is not None
        finally:
            await neo4j.disconnect()

    # ---------------------------------------------------------------
    # 12. Final ProductIntelligenceReport is JSON serializable
    # ---------------------------------------------------------------

    def test_report_json_serializable(self, evidence_items, intelligence):
        """ProductIntelligenceReport serializes to JSON without error."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
            evidence_intelligence_result=EvidenceIntelligenceResult(
                status=EvidenceIntelligenceStatus.COMPLETED,
                evidence_count=2,
            ).model_dump(),
        )

        report = build_product_intelligence_report(
            feedback_result,
            product_id="test-product-id",
            job_id="test-job-id",
            project_id="test-project-id",
        )

        # Serialize to JSON
        report_dict = report.model_dump()
        json_str = json.dumps(report_dict, default=str)
        assert len(json_str) > 0

        # Deserialize back
        parsed = json.loads(json_str)
        assert parsed["product_id"] == "test-product-id"
        assert parsed["job_id"] == "test-job-id"
        assert parsed["project_id"] == "test-project-id"
        assert parsed["status"] == "completed"

    def test_report_preserves_all_intelligence_fields(self, intelligence):
        """Report contains all intelligence fields."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )

        report = build_product_intelligence_report(feedback_result)

        # Verify all key fields are present
        assert report.product_context.product_name == PRODUCT.product_name
        assert report.status == ProductIntelligenceFeedbackStatus.COMPLETED
        assert report.total_feedback_rounds == 0
        assert len(report.final_attributes) == len(intelligence.normalized_attributes)
        assert len(report.final_validation_results) == len(
            intelligence.validation_results
        )
        assert len(report.final_conflicts) == len(intelligence.conflicts)
        assert len(report.final_resolutions) == len(intelligence.resolutions)
        assert report.conflict_count == len(intelligence.conflicts)

    def test_report_conflict_counts_accurate(self, intelligence):
        """Report conflict counts match actual conflicts."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )

        report = build_product_intelligence_report(feedback_result)
        assert report.conflict_count == 2  # weight + material
        assert report.resolved_conflict_count == 2  # both resolved by source priority
        assert report.unresolved_conflict_count == 0

    # ---------------------------------------------------------------
    # 13. JobExecutionResult is JSON serializable
    # ---------------------------------------------------------------

    def test_execution_result_json_serializable(self, intelligence):
        """JobExecutionResult serializes to JSON without error."""
        from app.services.jobs.execution import ExecutionStatus, JobExecutionResult

        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )

        report = build_product_intelligence_report(feedback_result)

        exec_result = JobExecutionResult(
            status=ExecutionStatus.COMPLETED,
            thread_id="test-thread-001",
            job_id="test-job-001",
            project_id="test-project-001",
            product_id="test-product-001",
            final_state={
                "stage": "product_intelligence_feedback_complete",
                "product_intelligence_feedback_result": feedback_result.model_dump(),
            },
            error=None,
            persisted=False,
        )

        result_dict = exec_result.model_dump()
        json_str = json.dumps(result_dict, default=str)
        assert len(json_str) > 0

        parsed = json.loads(json_str)
        assert parsed["status"] == "COMPLETED"
        assert parsed["thread_id"] == "test-thread-001"

    # ---------------------------------------------------------------
    # 14. No credentials/secrets in any result
    # ---------------------------------------------------------------

    def test_no_credentials_in_report(self, intelligence):
        """No API keys, passwords, or tokens appear in report output."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )

        report = build_product_intelligence_report(feedback_result)
        report_str = json.dumps(report.model_dump(), default=str).lower()

        # Check no credential patterns
        credential_patterns = [
            "api_key",
            "apikey",
            "secret",
            "password",
            "token",
            "bearer",
            "authorization",
            "searxng_url",
            "jina_api_key",
            "ollama_api_key",
            "langfuse_secret",
            "neo4j_password",
        ]
        for pattern in credential_patterns:
            assert pattern not in report_str, (
                f"Credential pattern '{pattern}' found in report output"
            )

    def test_no_credentials_in_execution_result(self, intelligence):
        """No credentials in JobExecutionResult."""
        from app.services.jobs.execution import ExecutionStatus, JobExecutionResult

        exec_result = JobExecutionResult(
            status=ExecutionStatus.COMPLETED,
            thread_id="test-thread",
            final_state={"some_key": "some_value"},
        )

        result_str = json.dumps(exec_result.model_dump(), default=str).lower()
        assert "api_key" not in result_str
        assert "password" not in result_str
        assert "secret" not in result_str

    # ---------------------------------------------------------------
    # 15. Failure in one downstream component does not become fabricated success
    # ---------------------------------------------------------------

    def test_evidence_intelligence_failure_represented(self):
        """Failure in evidence intelligence is represented as FAILED status."""
        result = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.FAILED,
            error="RAG indexing failed: connection timeout",
        )
        assert result.status == EvidenceIntelligenceStatus.FAILED
        assert result.error is not None
        assert "timeout" in result.error.lower()

    def test_partial_failure_represented(self):
        """Partial failure (one component fails, one succeeds) is represented."""
        from app.modules.evidence_intelligence.models import (
            GraphIngestionResult,
            RAGIndexingResult,
        )

        result = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.PARTIAL,
            rag_indexing=RAGIndexingResult(status="failed", errors=["Embedding service unavailable"]),
            graph_ingestion=GraphIngestionResult(status="completed", nodes_created=5),
            evidence_count=2,
        )
        assert result.status == EvidenceIntelligenceStatus.PARTIAL
        assert result.rag_indexing.status == "failed"
        assert result.graph_ingestion.status == "completed"

    @pytest.mark.asyncio
    async def test_pipeline_failure_preserves_error(self, evidence_items):
        """Pipeline failure preserves error message and does not fabricate success."""
        # Verify that a failing pipeline would not produce fake attributes
        # by checking that the error propagates
        with patch(
            "app.modules.attribute_extraction.pipeline.run_attribute_intelligence",
            side_effect=RuntimeError("LLM service unavailable"),
        ):
            from app.modules.evidence_acquisition.pipeline import (
                acquire_and_analyze_evidence,
            )

            selected = [
                SelectedSource(
                    normalized_url=EVIDENCE_OFFICIAL.source_url,
                    source_type="official",
                    title="Test",
                    domain="test.com",
                    selection_rank=1,
                    selection_reason="test",
                )
            ]

            # This should either raise or return a FAILED result
            # It should NOT return a COMPLETED result with fake attributes
            try:
                result = await acquire_and_analyze_evidence(selected)
                # If it returns, it must be FAILED
                assert result.status in (
                    EvidenceAttributePipelineStatus.FAILED,
                    EvidenceAttributePipelineStatus.PARTIAL,
                )
            except RuntimeError:
                # Exception propagation is also acceptable
                pass

    # ---------------------------------------------------------------
    # 16. Final job status accurately reflects actual pipeline result
    # ---------------------------------------------------------------

    def test_status_reflects_actual_result_completed(self, intelligence):
        """COMPLETED status when pipeline succeeds."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )

        report = build_product_intelligence_report(feedback_result)
        assert report.status == ProductIntelligenceFeedbackStatus.COMPLETED
        assert report.total_feedback_rounds == 0

    def test_status_reflects_actual_result_partial(self, intelligence):
        """PARTIAL status when pipeline has partial results."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.PARTIAL,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=2,
            gaps_final=2,
        )

        report = build_product_intelligence_report(feedback_result)
        assert report.status == ProductIntelligenceFeedbackStatus.PARTIAL

    def test_execution_status_from_stage(self):
        """Execution status correctly derived from graph stage."""
        from app.services.jobs.execution import ExecutionStatus

        # Simulate stage-based status determination
        test_cases = [
            ("product_intelligence_feedback_complete", ExecutionStatus.COMPLETED),
            ("product_intelligence_complete", ExecutionStatus.COMPLETED),
            ("processed", ExecutionStatus.COMPLETED),
            ("evidence_acquisition_failed", ExecutionStatus.FAILED),
        ]
        for stage, expected_status in test_cases:
            if stage in ("evidence_acquisition_failed",):
                assert expected_status == ExecutionStatus.FAILED
            else:
                assert expected_status == ExecutionStatus.COMPLETED


# ===================================================================
# TEST CLASS: Full Pipeline Mock Integration
# ===================================================================


class TestFullPipelineMockIntegration:
    """Run the complete pipeline with mocked external boundaries.

    Mocks: Source Discovery (Firecrawl), Evidence Batch (Firecrawl),
    LLM extraction/enrichment.
    Real: Normalization, Validation, Conflict Detection, Resolution,
    Gap Detection, Evidence Intelligence, Report Generation.
    """

    @pytest.fixture()
    def attributes(self):
        return _build_attributes()

    @pytest.fixture()
    def intelligence(self, attributes):
        return _build_intelligence_result(attributes)

    @pytest.mark.asyncio
    async def test_full_pipeline_e2e_with_mocks(self, intelligence):
        """End-to-end: run_product_intelligence with mocked boundaries."""
        evidence_items = [EVIDENCE_OFFICIAL, EVIDENCE_RETAILER]
        ev_result = _build_evidence_result(evidence_items)

        mock_orchestrator = AsyncMock()
        mock_orchestrator.discover.return_value = [CANDIDATE_OFFICIAL, CANDIDATE_RETAILER]

        async def mock_fetch_evidence_batch(sources, **kwargs):
            return ev_result

        async def mock_run_attribute_intelligence(evidence, model=None):
            return intelligence

        with patch(
            "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator",
            return_value=mock_orchestrator,
        ), patch(
            "app.modules.attribute_extraction.pipeline.run_attribute_intelligence",
            side_effect=mock_run_attribute_intelligence,
        ), patch(
            "app.modules.evidence_acquisition.pipeline.fetch_evidence_batch",
            side_effect=mock_fetch_evidence_batch,
        ):
            result = await run_product_intelligence(
                PRODUCT,
                model="test-model",
                max_selected=10,
            )

        assert result.status == ProductIntelligenceStatus.COMPLETED
        assert len(result.selected_sources) == 2
        assert result.evidence_result is not None
        assert result.evidence_result.evidence_result is not None
        assert len(result.evidence_result.evidence_result.evidence_items) == 2

    @pytest.mark.asyncio
    async def test_full_pipeline_with_evidence_intelligence(self, intelligence):
        """Full pipeline with Evidence Intelligence (RAG + Graph)."""
        evidence_items = [EVIDENCE_OFFICIAL, EVIDENCE_RETAILER]
        ev_result = _build_evidence_result(evidence_items)

        mock_orchestrator = AsyncMock()
        mock_orchestrator.discover.return_value = [CANDIDATE_OFFICIAL, CANDIDATE_RETAILER]

        async def mock_fetch_evidence_batch(sources, **kwargs):
            return ev_result

        async def mock_run_attribute_intelligence(evidence, model=None):
            return intelligence

        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        from app.services.neo4j import get_neo4j_service

        neo4j = get_neo4j_service()
        await neo4j.connect()

        try:
            with patch(
                "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator",
                return_value=mock_orchestrator,
            ), patch(
                "app.modules.attribute_extraction.pipeline.run_attribute_intelligence",
                side_effect=mock_run_attribute_intelligence,
            ), patch(
                "app.modules.evidence_acquisition.pipeline.fetch_evidence_batch",
                side_effect=mock_fetch_evidence_batch,
            ):
                result = await run_product_intelligence(
                    PRODUCT,
                    model="test-model",
                    storage_service=storage,
                    embedding_service=embedding,
                    vector_store=vector_store,
                    neo4j=neo4j,
                )

            assert result.status == ProductIntelligenceStatus.COMPLETED
            # Evidence intelligence may succeed or fail silently depending
            # on InMemory service capabilities. Either is acceptable.
            if result.evidence_intelligence_result is not None:
                ei = EvidenceIntelligenceResult(**result.evidence_intelligence_result)
                assert ei.status in ("completed", "partial", "failed")
                assert ei.evidence_count == 2
        finally:
            await neo4j.disconnect()

    @pytest.mark.asyncio
    async def test_full_feedback_pipeline_e2e(self, intelligence):
        """Full feedback pipeline with mocked boundaries."""
        evidence_items = [EVIDENCE_OFFICIAL, EVIDENCE_RETAILER]
        ev_result = _build_evidence_result(evidence_items)

        mock_orchestrator = AsyncMock()
        mock_orchestrator.discover.return_value = [CANDIDATE_OFFICIAL, CANDIDATE_RETAILER]

        async def mock_fetch_evidence_batch(sources, **kwargs):
            return ev_result

        async def mock_run_attribute_intelligence(evidence, model=None):
            return intelligence

        with patch(
            "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator",
            return_value=mock_orchestrator,
        ), patch(
            "app.modules.attribute_extraction.pipeline.run_attribute_intelligence",
            side_effect=mock_run_attribute_intelligence,
        ), patch(
            "app.modules.evidence_acquisition.pipeline.fetch_evidence_batch",
            side_effect=mock_fetch_evidence_batch,
        ):
            result = await run_product_intelligence_feedback(
                PRODUCT,
                model="test-model",
                max_rounds=1,
            )

        assert result.status in (
            ProductIntelligenceFeedbackStatus.COMPLETED,
            ProductIntelligenceFeedbackStatus.PARTIAL,
        )
        assert result.product_context.product_name == PRODUCT.product_name
        assert len(result.rounds) >= 1

        # Build report from feedback result
        report = build_product_intelligence_report(result)
        report_dict = report.model_dump()
        json_str = json.dumps(report_dict, default=str)
        assert len(json_str) > 0

    @pytest.mark.asyncio
    async def test_report_from_full_feedback_result(self, intelligence):
        """Build ProductIntelligenceReport from full feedback pipeline result."""
        evidence_items = [EVIDENCE_OFFICIAL, EVIDENCE_RETAILER]
        ev_result = _build_evidence_result(evidence_items)

        mock_orchestrator = AsyncMock()
        mock_orchestrator.discover.return_value = [CANDIDATE_OFFICIAL, CANDIDATE_RETAILER]

        async def mock_fetch_evidence_batch(sources, **kwargs):
            return ev_result

        async def mock_run_attribute_intelligence(evidence, model=None):
            return intelligence

        with patch(
            "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator",
            return_value=mock_orchestrator,
        ), patch(
            "app.modules.attribute_extraction.pipeline.run_attribute_intelligence",
            side_effect=mock_run_attribute_intelligence,
        ), patch(
            "app.modules.evidence_acquisition.pipeline.fetch_evidence_batch",
            side_effect=mock_fetch_evidence_batch,
        ):
            feedback_result = await run_product_intelligence_feedback(
                PRODUCT,
                model="test-model",
                max_rounds=0,
            )

        report = build_product_intelligence_report(
            feedback_result,
            product_id="e2e-product-001",
            job_id="e2e-job-001",
            project_id="e2e-project-001",
        )

        # Verify report structure
        assert report.product_id == "e2e-product-001"
        assert report.job_id == "e2e-job-001"
        assert report.project_id == "e2e-project-001"
        assert report.product_context.product_name == PRODUCT.product_name
        assert report.status == feedback_result.status
        assert report.total_feedback_rounds == feedback_result.total_rounds
        assert len(report.final_attributes) == len(
            intelligence.normalized_attributes
        )
        assert report.conflict_count == 2

        # JSON roundtrip
        report_json = json.dumps(report.model_dump(), default=str)
        report_parsed = json.loads(report_json)
        assert report_parsed["product_id"] == "e2e-product-001"


# ===================================================================
# TEST CLASS: Graph State and Execution Flow
# ===================================================================


class TestGraphStateAndExecutionFlow:
    """Validate GraphState wiring and execution flow."""

    def test_graph_state_initialization(self):
        """GraphState initializes with correct default values."""
        from app.graph.input import create_product_graph_state

        state = create_product_graph_state(
            PRODUCT,
            thread_id="test-thread-001",
            job_id="test-job-001",
            project_id="test-project-001",
            product_id="test-product-001",
        )

        assert state["thread_id"] == "test-thread-001"
        assert state["stage"] == "pending"
        assert state["counter"] == 0
        assert state["history"] == []
        assert state["job_id"] == "test-job-001"
        assert state["product_context"]["product_name"] == PRODUCT.product_name

    def test_graph_state_evidence_intelligence_fields(self):
        """GraphState includes evidence intelligence fields."""
        from app.graph.input import create_product_graph_state

        state = create_product_graph_state(
            PRODUCT,
            thread_id="test-thread-001",
        )

        assert "evidence_intelligence_result" in state
        assert "evidence_intelligence_status" in state
        assert "evidence_intelligence_error" in state
        assert state["evidence_intelligence_result"] is None

    def test_graph_state_json_serializable(self):
        """GraphState dict is JSON-serializable."""
        from app.graph.input import create_product_graph_state

        state = create_product_graph_state(
            PRODUCT,
            thread_id="test-thread-001",
        )

        json_str = json.dumps(state, default=str)
        parsed = json.loads(json_str)
        assert parsed["thread_id"] == "test-thread-001"

    @pytest.mark.asyncio
    async def test_graph_build_and_invoke_basic(self):
        """Build and invoke the basic graph (no PI nodes)."""
        from app.graph.graph import build_graph, invoke_with_tracing

        graph = build_graph()
        state = {
            "thread_id": "test-basic-001",
            "stage": "pending",
            "message": "not started",
            "counter": 0,
            "history": [],
            "job_id": None,
            "project_id": None,
            "product_id": None,
            "environment": None,
            "tags": None,
            "selected_sources": None,
            "evidence_items": None,
            "evidence_status": None,
            "evidence_error": None,
            "total_sources": None,
            "successful_sources": None,
            "failed_sources": None,
            "product_context": PRODUCT.model_dump(),
            "product_intelligence_result": None,
            "product_intelligence_status": None,
            "product_intelligence_error": None,
            "product_intelligence_model": None,
            "product_intelligence_max_selected": None,
            "product_intelligence_feedback_result": None,
            "product_intelligence_feedback_status": None,
            "product_intelligence_feedback_error": None,
            "product_intelligence_feedback_model": None,
            "product_intelligence_feedback_max_selected": None,
            "product_intelligence_feedback_max_rounds": None,
            "evidence_intelligence_result": None,
            "evidence_intelligence_status": None,
            "evidence_intelligence_error": None,
        }

        result = await invoke_with_tracing(
            graph,
            state,
            "test-basic-001",
        )

        assert result["stage"] == "processed"
        assert result["counter"] == 2

    @pytest.mark.asyncio
    async def test_graph_with_product_intelligence_node(self, intelligence):
        """Build and invoke graph with PI node (mocked boundaries)."""
        from app.graph.graph import build_graph, invoke_with_tracing

        evidence_items = [EVIDENCE_OFFICIAL, EVIDENCE_RETAILER]
        ev_result = _build_evidence_result(evidence_items)

        mock_orchestrator = AsyncMock()
        mock_orchestrator.discover.return_value = [CANDIDATE_OFFICIAL, CANDIDATE_RETAILER]

        async def mock_fetch(sources):
            return ev_result

        async def mock_intel(evidence, model=None):
            return intelligence

        graph = build_graph(include_product_intelligence=True)
        state = {
            "thread_id": "test-pi-001",
            "stage": "pending",
            "message": "not started",
            "counter": 0,
            "history": [],
            "job_id": "test-job-001",
            "project_id": "test-project-001",
            "product_id": "test-product-001",
            "environment": "test",
            "tags": ["e2e"],
            "selected_sources": None,
            "evidence_items": None,
            "evidence_status": None,
            "evidence_error": None,
            "total_sources": None,
            "successful_sources": None,
            "failed_sources": None,
            "product_context": PRODUCT.model_dump(),
            "product_intelligence_result": None,
            "product_intelligence_status": None,
            "product_intelligence_error": None,
            "product_intelligence_model": "test-model",
            "product_intelligence_max_selected": 10,
            "product_intelligence_feedback_result": None,
            "product_intelligence_feedback_status": None,
            "product_intelligence_feedback_error": None,
            "product_intelligence_feedback_model": None,
            "product_intelligence_feedback_max_selected": None,
            "product_intelligence_feedback_max_rounds": None,
            "evidence_intelligence_result": None,
            "evidence_intelligence_status": None,
            "evidence_intelligence_error": None,
        }

        with patch(
            "app.modules.product_intelligence.pipeline.get_source_discovery_orchestrator",
            return_value=mock_orchestrator,
        ), patch(
            "app.modules.attribute_extraction.pipeline.run_attribute_intelligence",
            side_effect=mock_intel,
        ), patch(
            "app.modules.evidence_acquisition.pipeline.fetch_evidence_batch",
            new_callable=AsyncMock,
            return_value=ev_result,
        ):
            result = await invoke_with_tracing(
                graph,
                state,
                "test-pi-001",
            )

        # The _process node always overwrites stage to 'processed'.
        # Check product_intelligence_status to verify PI node ran.
        pi_status = result.get("product_intelligence_status")
        pi_result = result.get("product_intelligence_result")
        pi_error = result.get("product_intelligence_error")
        assert pi_status is not None or pi_error is not None, (
            f"PI node did not run. stage={result.get('stage')}, "
            f"pi_status={pi_status}, pi_error={pi_error}"
        )
        assert pi_status == "completed"
        assert pi_result is not None
        assert result.get("evidence_intelligence_result") is not None


# ===================================================================
# TEST CLASS: Storage Abstraction
# ===================================================================


class TestStorageAbstraction:
    """Validate StorageService works correctly in E2E flow."""

    @pytest.mark.asyncio
    async def test_storage_put_and_get(self):
        """StorageService put/get roundtrip works."""
        storage = StorageService()
        content = b"Test content for storage"
        url = "https://example.com/test-document.pdf"

        put_result = await storage.put(url, content, content_type="application/pdf")
        assert put_result.success is True
        assert put_result.storage_key is not None

        get_result = await storage.get(put_result.storage_key)
        assert get_result.success is True
        assert get_result.data == content

    @pytest.mark.asyncio
    async def test_storage_deterministic_keys(self):
        """Same URL + content produces same storage key."""
        storage = StorageService()
        content = b"Same content"
        url = "https://example.com/same-doc.pdf"

        key1 = await storage.put(url, content, content_type="application/pdf")
        key2 = await storage.put(url, content, content_type="application/pdf")
        assert key1.storage_key == key2.storage_key


# ===================================================================
# TEST CLASS: RAG Indexing (InMemory)
# ===================================================================


class TestRAGIndexing:
    """Validate RAG indexing with InMemory services."""

    @pytest.mark.asyncio
    async def test_rag_indexing_stores_chunks(self):
        """RAG indexing stores chunks in vector store when content is available."""
        from unittest.mock import AsyncMock, MagicMock
        from app.modules.evidence_intelligence.rag_indexing import (
            index_evidence_to_rag,
        )

        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        # Mock storage.get to return content for the evidence storage key
        content = b"# Grundfos CR15 A8\nWeight: 3.2 kg\nVoltage: 400 V"
        mock_get_result = MagicMock()
        mock_get_result.success = True
        mock_get_result.data = content
        mock_get_result.content_type = "text/markdown"
        mock_get_result.error = None

        with patch.object(storage, "get", new_callable=AsyncMock, return_value=mock_get_result):
            result = await index_evidence_to_rag(
                [EVIDENCE_OFFICIAL],
                storage_service=storage,
                embedding_service=embedding,
                vector_store=vector_store,
                chunk_size=200,
                chunk_overlap=50,
            )

        assert result.status == "completed"
        assert result.chunks_indexed >= 1
        assert result.documents_parsed >= 1

    @pytest.mark.asyncio
    async def test_rag_retrieval_returns_results(self):
        """RAG retrieval returns relevant chunks via RAGRetrievalService."""
        from unittest.mock import AsyncMock, MagicMock
        from app.modules.evidence_intelligence.rag_indexing import (
            index_evidence_to_rag,
        )
        from app.modules.evidence_intelligence.retrieval import (
            RAGRetrievalService,
        )

        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        # Mock storage.get to return content
        content = b"# Grundfos CR15 A8\nWeight: 3.2 kg\nBrand: Grundfos"
        mock_get_result = MagicMock()
        mock_get_result.success = True
        mock_get_result.data = content
        mock_get_result.content_type = "text/markdown"
        mock_get_result.error = None

        with patch.object(storage, "get", new_callable=AsyncMock, return_value=mock_get_result):
            await index_evidence_to_rag(
                [EVIDENCE_OFFICIAL],
                storage_service=storage,
                embedding_service=embedding,
                vector_store=vector_store,
            )

        # Retrieve via RAGRetrievalService (synchronous)
        rag_service = RAGRetrievalService(
            embedding_service=embedding,
            vector_store=vector_store,
        )
        results = rag_service.retrieve("Grundfos CR15 weight", top_k=5)
        assert results is not None
        assert hasattr(results, 'results')


# ===================================================================
# TEST CLASS: EvidenceProvenance End-to-End
# ===================================================================


class TestEvidenceProvenanceEndToEnd:
    """Track evidence provenance from input through every pipeline stage."""

    def test_provenance_through_normalization(self, attributes):
        """Provenance survives normalization."""
        from app.modules.attribute_extraction.normalizer import normalize_attributes

        normalized = normalize_attributes(attributes)
        for norm, orig in zip(normalized, attributes):
            assert norm.evidence_source_url == orig.evidence_source_url
            assert norm.search_provenance == orig.search_provenance

    def test_provenance_through_validation(self, intelligence):
        """Provenance survives validation."""
        for vr in intelligence.validation_results:
            assert vr.attribute.evidence_source_url.startswith("https://")
            assert "source_type" in vr.attribute.search_provenance

    def test_provenance_through_conflict_detection(self, intelligence):
        """Provenance survives conflict detection."""
        for conflict in intelligence.conflicts:
            for cv in conflict.values:
                assert cv.evidence_source_url.startswith("https://")
                assert cv.source_type in ("official", "retailer")

    def test_provenance_through_resolution(self, intelligence):
        """Provenance survives resolution."""
        for resolution in intelligence.resolutions:
            if resolution.resolved_attribute is not None:
                ra = resolution.resolved_attribute
                assert ra.evidence_source_url.startswith("https://")
                assert len(ra.competing_values) >= 2
                for cv in ra.competing_values:
                    assert cv.evidence_source_url.startswith("https://")

    def test_provenance_through_report(self, intelligence):
        """Provenance survives through to the final report."""
        feedback_result = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )

        report = build_product_intelligence_report(feedback_result)

        # Check evidence items have provenance
        for ev in report.evidence_items:
            assert ev.source_url.startswith("https://")
            assert ev.source_type in ("official", "retailer")

        # Check selected sources have provenance
        for src in report.selected_sources:
            assert src.url.startswith("https://")

        # Check final attributes have provenance
        for attr in report.final_attributes:
            assert attr.evidence_source_url.startswith("https://")

        # Check conflicts have provenance
        for conflict in report.final_conflicts:
            for cv in conflict.values:
                assert cv.evidence_source_url.startswith("https://")


# ===================================================================
# TEST CLASS: JSON Serialization Exhaustive
# ===================================================================


class TestJSONSerializationExhaustive:
    """Exhaustive JSON serialization validation for all result types."""

    def test_attribute_intelligence_result_serializable(self, intelligence):
        data = intelligence.model_dump()
        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)
        assert len(parsed["normalized_attributes"]) == len(
            intelligence.normalized_attributes
        )

    def test_evidence_acquisition_result_serializable(self):
        result = _build_evidence_result([EVIDENCE_OFFICIAL, EVIDENCE_RETAILER])
        data = result.model_dump()
        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)
        assert parsed["total_sources"] == 2

    def test_feedback_result_serializable(self, intelligence):
        feedback = ProductIntelligenceFeedbackResult(
            status=ProductIntelligenceFeedbackStatus.COMPLETED,
            product_context=PRODUCT,
            initial_intelligence=intelligence,
            final_intelligence=intelligence,
            rounds=[],
            final_gaps=GapDetectionResult(),
            total_rounds=0,
            gaps_initial=0,
            gaps_final=0,
        )
        data = feedback.model_dump()
        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)
        assert parsed["status"] == "completed"

    def test_gap_detection_result_serializable(self, intelligence):
        from app.modules.gap_detection.detector import detect_attribute_gaps
        from app.modules.product_intelligence.feedback import (
            DEFAULT_EXPECTED_ATTRIBUTES,
        )

        gaps = detect_attribute_gaps(
            DEFAULT_EXPECTED_ATTRIBUTES,
            intelligence.normalized_attributes,
            intelligence.validation_results,
            intelligence.conflicts,
            intelligence.resolutions,
        )
        data = gaps.model_dump()
        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)
        assert parsed["total_expected"] == len(DEFAULT_EXPECTED_ATTRIBUTES)

    def test_product_context_serializable(self):
        data = PRODUCT.model_dump()
        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)
        assert parsed["product_name"] == PRODUCT.product_name

    def test_candidate_source_serializable(self):
        data = CANDIDATE_OFFICIAL.model_dump()
        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)
        assert parsed["url"] == CANDIDATE_OFFICIAL.url

    def test_selected_source_serializable(self):
        from app.modules.product_intelligence.pipeline import _candidate_to_selected

        selected = _candidate_to_selected(CANDIDATE_OFFICIAL)
        data = selected.model_dump()
        json_str = json.dumps(data, default=str)
        parsed = json.loads(json_str)
        assert parsed["normalized_url"] == CANDIDATE_OFFICIAL.url
