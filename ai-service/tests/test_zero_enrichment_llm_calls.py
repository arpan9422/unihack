"""Regression tests ensuring ZERO redundant enrichment LLM calls occur in the pipeline."""
import pytest
from unittest.mock import AsyncMock, patch

from app.modules.attribute_extraction.enricher import enrich_attribute
from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    EnrichmentStatus,
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.normalizer import normalize_attributes
from app.modules.attribute_extraction.validator import validate_attributes
from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts
from app.modules.attribute_extraction.resolver import resolve_conflict
from app.modules.evidence_acquisition.models import EvidenceItem
from app.modules.source_discovery.models import ProductContext
from app.modules.product_intelligence.report import ProductIntelligenceReport


def _make_evidence(url: str = "https://example.com/spec") -> EvidenceItem:
    return EvidenceItem(
        source_url=url,
        source_type="OFFICIAL",
        title="Official Spec Sheet",
        markdown="Voltage: 120V. Sound level: 47 dBA. Cycles: 8.",
    )


def _make_attribute(name: str = "voltage_rating", val: str = "120V", url: str = "https://example.com/spec") -> ExtractedAttribute:
    return ExtractedAttribute(
        attribute_name=name,
        value=val,
        confidence=0.95,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url=url,
        supporting_text=f"Supporting text for {name}",
        search_provenance={"query": "spec"},
        metadata={"category": "Dishwashers"},
    )


@pytest.mark.asyncio
async def test_enrich_attribute_default_zero_llm_calls():
    """Default enrich_attribute performs deterministic enrichment without calling LLMService."""
    attr = _make_attribute()
    ev = _make_evidence()

    with patch("app.modules.attribute_extraction.enricher.get_llm_service") as mock_get_service:
        res = await enrich_attribute(attr, ev)
        mock_get_service.assert_not_called()

    assert res.enrichment_status == EnrichmentStatus.ENRICHED
    assert res.original == attr
    assert "evidence_source:OFFICIAL" in res.enrichment_source
    assert res.enrichment_notes == attr.supporting_text


@pytest.mark.asyncio
async def test_enrich_attributes_batch_zero_llm_calls_for_all_attributes():
    """enrich_attributes_batch enriches 50 attributes with 0 LLM calls."""
    ev = _make_evidence()
    attrs = [_make_attribute(f"attr_{i}", f"val_{i}") for i in range(50)]

    with patch("app.modules.attribute_extraction.enricher.get_llm_service") as mock_get_service:
        enriched_list = await enrich_attributes_batch(attrs, [ev])
        mock_get_service.assert_not_called()

    assert len(enriched_list) == 50
    for enriched in enriched_list:
        assert enriched.enrichment_status == EnrichmentStatus.ENRICHED
        assert enriched.original.confidence == 0.95
        assert enriched.original.search_provenance == {"query": "spec"}


@pytest.mark.asyncio
async def test_full_downstream_stages_compatibility():
    """Verify normalization, enrichment, validation, and conflict resolution work seamlessly together."""
    ev = _make_evidence()
    a1 = _make_attribute("voltage_rating", "120V")
    a1.confidence = 0.99
    a2 = _make_attribute("voltage_rating", "240V")
    a2.confidence = 0.70

    # 1. Normalize
    norm = normalize_attributes([a1, a2])
    assert len(norm) == 2

    # 2. Deterministic Enrichment (0 LLM calls)
    with patch("app.modules.attribute_extraction.enricher.get_llm_service") as mock_llm:
        enriched = await enrich_attributes_batch(norm, [ev])
        mock_llm.assert_not_called()
    assert len(enriched) == 2

    # 3. Validation
    val_results = validate_attributes(norm, [ev])
    assert all(v.is_valid for v in val_results)

    # 4. Conflict detection & resolution
    conflicts = detect_attribute_conflicts(norm)
    assert len(conflicts) == 1
    resolution = resolve_conflict(conflicts[0])
    assert resolution.status.value == "resolved"


from app.modules.product_intelligence.report import build_product_intelligence_report


@pytest.mark.asyncio
async def test_canonical_report_generation_from_deterministic_enrichment():
    """Canonical report builds cleanly with deterministic enrichment results."""
    ctx = ProductContext(
        product_name="Frigidaire PDSH4816AF",
        brand="FRIGIDAIRE",
        model_number="PDSH4816AF",
        category="Dishwashers",
    )
    ev = _make_evidence()
    a1 = _make_attribute("model_number", "PDSH4816AF")
    a2 = _make_attribute("sound_level", "47 dBA")

    enriched = await enrich_attributes_batch([a1, a2], [ev])
    val_results = validate_attributes([a1, a2], [ev])

    fake_state = {
        "product_context": ctx.model_dump(),
        "product_intelligence_result": {
            "status": "completed",
            "attribute_result": {
                "attributes": [a1.model_dump(), a2.model_dump()],
                "normalized_attributes": [a1.model_dump(), a2.model_dump()],
                "enriched_attributes": [e.model_dump() for e in enriched],
                "validation_results": [v.model_dump() for v in val_results],
                "conflicts": [],
                "resolutions": [],
                "status": "completed",
            },
            "evidence_result": {
                "status": "success",
                "evidence_result": {
                    "evidence_items": [ev.model_dump()],
                },
            },
        },
    }

    report = build_product_intelligence_report(fake_state, product_context=ctx, job_id="test-job")
    canonical = report.to_canonical_response()
    assert canonical.product.brand.value == "FRIGIDAIRE"
    assert canonical.product.mpn.value == "PDSH4816AF"
    assert canonical.schema_version == "0.1.0"
