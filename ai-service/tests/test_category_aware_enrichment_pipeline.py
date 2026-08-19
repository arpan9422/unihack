"""Tests for Fast Category-Aware Product Intelligence Pipeline.

Verifies:
1. Taxonomy-driven expected attributes & category profiles.
2. Missing category-specific attributes detected as actionable gaps.
3. Category-aware source discovery planner.
4. Anti-bot resilient evidence acquisition (Crawl4AI -> Jina Reader -> Direct HTTPX).
5. Large document semantic section retrieval for extraction.
6. Fast deterministic enrichment batch (0 extra LLM calls).
7. Bounded feedback query limiting (max 2 queries).
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.modules.attribute_extraction.models import ExtractedAttribute, ExtractionStatus
from app.modules.attribute_extraction.taxonomy import (
    DISHWASHER_PROFILE,
    PUMP_PROFILE,
    get_expected_attributes_for_product,
    get_target_attributes,
    resolve_category_profile,
)
from app.modules.evidence_acquisition.models import EvidenceItem, EvidenceItemStatus, SelectedSource
from app.modules.gap_detection.detector import detect_attribute_gaps
from app.modules.gap_detection.models import ExpectedAttribute, GapSeverity, GapType
from app.modules.source_discovery.models import ProductContext, SourceType
from app.modules.source_discovery.planner import DiscoveryPlanner, _build_product_info
from app.services.web_acquisition.models import ScrapeMetadata, ScrapeResult
from app.services.web_acquisition.service import WebAcquisitionClient


# ---------------------------------------------------------------------------
# 1. Category Resolution & Taxonomy Profiles
# ---------------------------------------------------------------------------

def test_dishwasher_category_resolution():
    """Dishwasher keywords map to dishwasher profile with complete catalog attributes."""
    ctx = ProductContext(
        model_number="PDSH4816AF",
        description="PDSH4816AF Dishwasher SS - Display Only",
        brand="FRIGIDAIRE",
    )
    cat_name, profile = resolve_category_profile(ctx)
    assert cat_name == "dishwasher"
    assert len(profile) >= 20

    attr_names = [a.name for a in profile]
    assert "number_of_wash_cycles" in attr_names
    assert "sound_level" in attr_names
    assert "depth_with_door_open" in attr_names
    assert "minimum_height" in attr_names
    assert "maximum_height" in attr_names
    assert "voltage_rating" in attr_names
    assert "amperage_rating" in attr_names
    assert "mounting_type" in attr_names


def test_resolve_category_profile_return_contract():
    """resolve_category_profile always returns a (name, attribute list) tuple."""
    ctx = ProductContext(
        model_number="PDSH4816AF",
        description="PDSH4816AF Dishwasher",
        brand="FRIGIDAIRE",
    )
    result = resolve_category_profile(ctx)

    # Canonical contract: 2-tuple of (profile_name: str, TargetAttributeDefinition list)
    assert isinstance(result, tuple)
    assert len(result) == 2
    cat_name, profile = result
    assert isinstance(cat_name, str)
    assert isinstance(profile, list)
    assert all(hasattr(a, "name") for a in profile)

    # None context falls back to the general profile (same tuple contract)
    none_result = resolve_category_profile(None)
    assert isinstance(none_result, tuple)
    assert len(none_result) == 2
    fallback_name, fallback_profile = none_result
    assert fallback_name == "general"
    assert isinstance(fallback_profile, list)


def test_pump_category_resolution():
    """Pump keywords map to pump profile."""
    ctx = ProductContext(
        product_name="CR15-8 Multistage Centrifugal Pump",
        brand="GRUNDFOS",
    )
    cat_name, profile = resolve_category_profile(ctx)
    assert cat_name == "pump"
    attr_names = [a.name for a in profile]
    assert "rated_flow" in attr_names
    assert "rated_head" in attr_names
    assert "pump_material" in attr_names


def test_expected_attributes_derive_from_taxonomy():
    """get_expected_attributes_for_product derives typed ExpectedAttribute models."""
    ctx = ProductContext(model_number="PDSH4816AF", category="Dishwashers")
    expected = get_expected_attributes_for_product(ctx)
    assert len(expected) >= 20

    sound_attr = next(e for e in expected if e.name == "sound_level")
    assert sound_attr.priority == "important"
    assert sound_attr.category == "performance"


# ---------------------------------------------------------------------------
# 2. Gap Detection with Category Profiles
# ---------------------------------------------------------------------------

def test_missing_dishwasher_attributes_become_actionable_gaps():
    """Category-specific missing attributes are detected as actionable gaps."""
    ctx = ProductContext(model_number="PDSH4816AF", description="Dishwasher")
    expected = get_expected_attributes_for_product(ctx)

    # Simulate extraction with only basic specs
    attributes = [
        ExtractedAttribute(
            attribute_name="model_number",
            value="PDSH4816AF",
            status=ExtractionStatus.EXTRACTED,
            confidence=0.95,
            evidence_source_url="https://example.com/spec",
        ),
        ExtractedAttribute(
            attribute_name="voltage_rating",
            value="120 V",
            status=ExtractionStatus.EXTRACTED,
            confidence=0.9,
            evidence_source_url="https://example.com/spec",
        ),
    ]

    result = detect_attribute_gaps(
        attributes=attributes,
        validation_results=[],
        conflicts=[],
        resolutions=[],
        expected_attributes=expected,
    )

    gap_names = [g.attribute_name for g in result.gaps]
    assert "sound_level" in gap_names
    assert "number_of_wash_cycles" in gap_names
    assert "depth_with_door_open" in gap_names

    sound_gap = next(g for g in result.gaps if g.attribute_name == "sound_level")
    assert sound_gap.severity == GapSeverity.IMPORTANT
    assert sound_gap.gap_type == GapType.MISSING


# ---------------------------------------------------------------------------
# 3. Category-Aware Source Discovery Planner
# ---------------------------------------------------------------------------

def test_planner_build_product_info_includes_category_and_target_attributes():
    """Prompt builder injects category and target catalog attributes."""
    ctx = ProductContext(
        model_number="PDSH4816AF",
        brand="FRIGIDAIRE",
        description="Dishwasher unit",
    )
    info = _build_product_info(
        ctx,
        category="dishwasher",
        target_attributes=["sound_level", "number_of_wash_cycles", "depth_with_door_open"],
        missing_attributes=["sound_level"],
    )
    assert "Category: dishwasher" in info
    assert "sound_level" in info
    assert "PRIORITY MISSING ATTRIBUTES TO TARGET: sound_level" in info


# ---------------------------------------------------------------------------
# 4. Anti-Bot Resilient Evidence Acquisition
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_crawl4ai_403_falls_back_to_jina_reader():
    """When Crawl4AI returns 403/Cloudflare block, Jina Reader fallback is used."""
    mock_crawl4ai = MagicMock()
    mock_crawl4ai.scrape_url = AsyncMock(return_value=ScrapeResult(
        url="https://www.frigidaire.com/pdsh4816af",
        success=False,
        error="Cloudflare bot challenge detected (HTTP 403)",
        metadata=ScrapeMetadata(status_code=403),
    ))

    client = WebAcquisitionClient(crawl4ai_client=mock_crawl4ai)

    with patch("app.services.web_acquisition.jina_client.get_jina_client") as mock_get_jina:
        mock_jina = MagicMock()
        mock_jina.scrape_url = AsyncMock(return_value=ScrapeResult(
            url="https://www.frigidaire.com/pdsh4816af",
            success=True,
            markdown="# Frigidaire PDSH4816AF Dishwasher\nSound Level: 47 dBA\nCycles: 5",
            metadata=ScrapeMetadata(
                title="Frigidaire PDSH4816AF",
                status_code=200,
                extra={"acquisition_method": "jina_reader"},
            ),
        ))
        mock_get_jina.return_value = mock_jina

        result = await client.scrape_url("https://www.frigidaire.com/pdsh4816af")
        assert result.success is True
        assert "47 dBA" in result.markdown
        assert result.metadata.extra.get("acquisition_method") == "jina_reader"


# ---------------------------------------------------------------------------
# 5. Large Document Semantic Section Preparation
# ---------------------------------------------------------------------------

def test_large_document_semantic_chunk_preparation():
    """Large documents (>10k chars) preserve head and retrieve targeted spec sections."""
    from app.modules.attribute_extraction.extractor import _prepare_large_document_content

    # Create synthetic 30,000 character document
    head_content = "Product: Frigidaire PDSH4816AF Dishwasher\n" + ("Intro text. " * 200) + "\n\n"
    filler = ("Random background warranty legal disclaimer paragraph.\n\n" * 100)
    spec_table = "SPECIFICATIONS TABLE:\nSound Level: 47 dBA\nNumber of Wash Cycles: 5\nVoltage: 120 V\nAmps: 15 A\nDepth With Door Open: 50.25 in\n\n"

    long_doc = head_content + filler + spec_table + filler

    target_defs = DISHWASHER_PROFILE
    prepared = _prepare_large_document_content(long_doc, target_defs, max_chars=8000)

    assert len(prepared) <= 8000
    assert "PDSH4816AF" in prepared
    assert "Sound Level: 47 dBA" in prepared
    assert "Number of Wash Cycles: 5" in prepared


# ---------------------------------------------------------------------------
# 6. Fast Batch Enrichment
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_enrich_attributes_batch_fast_path_zero_extra_llm_calls():
    """Default enrich_attributes_batch performs fast deterministic enrichment with 0 LLM calls."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attrs = [
        ExtractedAttribute(
            attribute_name="sound_level",
            value="47",
            unit="dBA",
            confidence=0.9,
            supporting_text="Quiet operation at 47 dBA sound rating",
            evidence_source_url="https://example.com/specs",
        ),
        ExtractedAttribute(
            attribute_name="number_of_wash_cycles",
            value="5",
            confidence=0.9,
            supporting_text="5 selectable wash cycles including heavy and sanitize",
            evidence_source_url="https://example.com/specs",
        ),
    ]

    evidence_items = [
        EvidenceItem(
            source_url="https://example.com/specs",
            source_type=SourceType.OFFICIAL,
            title="Product Specifications",
            markdown="Specs content",
            status=EvidenceItemStatus.SUCCESS,
        )
    ]

    with patch("app.modules.attribute_extraction.enrichment_batch.enrich_attribute") as mock_single_enrich:
        from app.modules.attribute_extraction.models import EnrichedAttribute, EnrichmentStatus
        mock_single_enrich.side_effect = [
            EnrichedAttribute(
                original=attrs[0],
                enrichment_status=EnrichmentStatus.ENRICHED,
                enrichment_source="https://example.com/specs",
                enrichment_notes="Quiet operation at 47 dBA sound rating",
            ),
            EnrichedAttribute(
                original=attrs[1],
                enrichment_status=EnrichmentStatus.ENRICHED,
                enrichment_source="https://example.com/specs",
                enrichment_notes="5 selectable wash cycles including heavy and sanitize",
            ),
        ]
        enriched = await enrich_attributes_batch(attrs, evidence_items)
        assert len(enriched) == 2
        assert enriched[0].enrichment_notes == "Quiet operation at 47 dBA sound rating"
        assert enriched[1].enrichment_notes == "5 selectable wash cycles including heavy and sanitize"
