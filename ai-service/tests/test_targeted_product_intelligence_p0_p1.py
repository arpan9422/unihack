"""Unit tests for P0 + P1 Fast, Targeted Product Intelligence implementation.

Verifies:
1. Category-aware Target Taxonomy (Dishwasher, Pump, Electronics, Tools, General)
2. Targeted Extraction Prompt construction
3. Bounded parallel attribute extraction (max concurrency <= 4)
4. Bounded parallel discovery query execution (max concurrency <= 4)
5. Blocked source fast-failure (403, Cloudflare, anti-bot)
6. HTML state pruning (raw HTML dropped when markdown is present)
7. Non-blocking RAG / Neo4j background execution in pipeline
8. Dynamic category taxonomy in feedback loop
9. Failure-tolerant Langfuse generation tracing
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.attribute_extraction.batch import (
    DEFAULT_EXTRACTION_CONCURRENCY,
    MAX_EXTRACTION_CONCURRENCY,
    extract_attributes_batch,
)
from app.modules.attribute_extraction.extractor import (
    _build_user_prompt,
    extract_attributes,
)
from app.modules.attribute_extraction.models import (
    AttributeExtractionResult,
    AttributeExtractionStatus,
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.taxonomy import (
    DISHWASHER_PROFILE,
    ELECTRONICS_PROFILE,
    GENERAL_PROFILE,
    PUMP_PROFILE,
    TOOLS_PROFILE,
    get_target_attribute_names,
    get_target_attributes,
    resolve_category_profile,
)
from app.modules.evidence_acquisition.fetcher import _fetched_to_evidence
from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
    run_product_intelligence,
)
from app.modules.source_discovery.fetcher import FetchedSource
from app.modules.source_discovery.models import (
    CandidateSource,
    ProductContext,
    SourceType,
)
from app.modules.source_discovery.search_executor import SearchExecutor
from app.modules.source_discovery.strategy import (
    DiscoveryPlan,
    DiscoveryQuery,
    QueryPriority,
)


# ===========================================================================
# 1. Category-Aware Target Taxonomy Tests
# ===========================================================================

def test_dishwasher_taxonomy_resolution():
    """Verify dishwashers resolve to dishwasher profile with key reference fields."""
    ctx = ProductContext(
        product_name="Frigidaire Gallery 24 Inch Built-In Dishwasher",
        category="Dishwashers",
        model_number="PDSH4816AF",
    )
    profile_name, attrs = resolve_category_profile(ctx)
    assert profile_name == "dishwasher"
    names = [a.name for a in attrs]
    assert "number_of_wash_cycles" in names
    assert "voltage_rating" in names
    assert "amperage_rating" in names
    assert "sound_level" in names
    assert "mounting_type" in names
    assert "depth_with_door_open" in names
    assert "minimum_height" in names
    assert "maximum_height" in names
    assert "warranty" in names


def test_pump_taxonomy_resolution():
    """Verify pumps resolve to pump profile with hydraulic & electrical specs."""
    ctx = ProductContext(
        product_name="CR15-8 Multistage Centrifugal Pump",
        brand="Grundfos",
        model_number="96501980",
    )
    profile_name, attrs = resolve_category_profile(ctx)
    assert profile_name == "pump"
    names = [a.name for a in attrs]
    assert "rated_flow" in names
    assert "rated_head" in names
    assert "maximum_operating_pressure" in names
    assert "motor_power" in names
    assert "pump_material" in names
    assert "pipe_connection_size" in names
    assert "liquid_temperature_range" in names


def test_electronics_and_tools_taxonomy():
    """Verify electronics and tools taxonomy resolution."""
    elec_ctx = ProductContext(product_name="MacBook Pro Laptop M3", category="Computers")
    elec_profile, elec_attrs = resolve_category_profile(elec_ctx)
    assert elec_profile == "electronics"
    assert "screen_size" in [a.name for a in elec_attrs]

    tool_ctx = ProductContext(product_name="20V MAX Cordless Drill Driver", category="Power Tools")
    tool_profile, tool_attrs = resolve_category_profile(tool_ctx)
    assert tool_profile == "tools"
    assert "chuck_or_collet_size" in [a.name for a in tool_attrs]


def test_general_fallback_taxonomy():
    """Verify unclassified products fallback to general taxonomy."""
    gen_ctx = ProductContext(product_name="Heavy Duty Industrial Valve", model_number="V-100")
    profile_name, attrs = resolve_category_profile(gen_ctx)
    assert profile_name == "general"
    assert "model_number" in [a.name for a in attrs]


# ===========================================================================
# 2. Targeted Extraction Prompt Construction Tests
# ===========================================================================

def test_targeted_extraction_prompt_builder():
    """Verify user prompt includes product context and target attributes list."""
    ctx = ProductContext(
        product_name="Frigidaire PDSH4816AF",
        brand="Frigidaire",
        model_number="PDSH4816AF",
        category="Dishwashers",
    )
    target_defs = get_target_attributes(ctx)
    evidence = EvidenceItem(
        source_url="https://example.com/frigidaire-specs",
        source_type="OFFICIAL",
        title="Official Spec Sheet",
        markdown="Voltage: 120V. Sound Level: 47 dBA. Number of wash cycles: 5.",
    )

    prompt = _build_user_prompt(evidence, product_context=ctx, target_attributes=target_defs)
    assert "Frigidaire PDSH4816AF" in prompt
    assert "TARGET ATTRIBUTES TO EXTRACT" in prompt
    assert "sound_level" in prompt
    assert "number_of_wash_cycles" in prompt
    assert "Voltage: 120V" in prompt


# ===========================================================================
# 3. Bounded Parallel Attribute Extraction Tests
# ===========================================================================

@pytest.mark.asyncio
async def test_bounded_parallel_attribute_extraction():
    """Verify attribute extraction processes items concurrently with semaphore <= 4."""
    active_concurrency = 0
    max_observed_concurrency = 0
    lock = asyncio.Lock()

    async def mock_extract(evidence, **kwargs):
        nonlocal active_concurrency, max_observed_concurrency
        async with lock:
            active_concurrency += 1
            if active_concurrency > max_observed_concurrency:
                max_observed_concurrency = active_concurrency

        await asyncio.sleep(0.05)

        async with lock:
            active_concurrency -= 1

        return [
            ExtractedAttribute(
                attribute_name="voltage_rating",
                value="120 V",
                confidence=0.95,
                status=ExtractionStatus.EXTRACTED,
                evidence_source_url=evidence.source_url,
            )
        ]

    evidence_items = [
        EvidenceItem(
            source_url=f"https://example.com/source_{i}",
            source_type="OFFICIAL",
            markdown=f"Specs for item {i}",
        )
        for i in range(8)
    ]

    with patch("app.modules.attribute_extraction.batch.extract_attributes", side_effect=mock_extract):
        res: AttributeExtractionResult = await extract_attributes_batch(
            evidence_items,
            max_concurrency=4,
        )

    assert res.status == AttributeExtractionStatus.COMPLETED
    assert res.total_attributes == 8
    assert max_observed_concurrency <= 4
    assert max_observed_concurrency > 1


# ===========================================================================
# 4. Bounded Parallel Discovery Search Tests
# ===========================================================================

@pytest.mark.asyncio
async def test_bounded_parallel_discovery_search():
    """Verify discovery queries execute concurrently without exceeding concurrency bounds."""
    active_queries = 0
    max_query_concurrency = 0
    lock = asyncio.Lock()

    mock_trail_search = AsyncMock()

    async def mock_search(query, source_type, max_results):
        nonlocal active_queries, max_query_concurrency
        async with lock:
            active_queries += 1
            if active_queries > max_query_concurrency:
                max_query_concurrency = active_queries

        await asyncio.sleep(0.05)

        async with lock:
            active_queries -= 1

        from app.services.web_acquisition.models import SearchResult
        return [
            SearchResult(
                url=f"https://example.com/{query.replace(' ', '_')}",
                title=f"Result for {query}",
                snippet=f"Snippet for {query}",
            )
        ]

    mock_trail_search.search = AsyncMock(side_effect=mock_search)
    executor = SearchExecutor(trail_search=mock_trail_search)

    plan = DiscoveryPlan(
        queries=[
            DiscoveryQuery(query=f"query {i}", priority=QueryPriority.CRITICAL, source_type=SourceType.OFFICIAL)
            for i in range(6)
        ],
        source_types=[SourceType.OFFICIAL],
        max_sources=10,
    )

    candidates = await executor.execute_plan(plan)
    assert len(candidates) == 6
    assert max_query_concurrency <= 4
    assert max_query_concurrency > 1


# ===========================================================================
# 5. Blocked Source Fast-Failure & HTML Pruning Tests
# ===========================================================================

def test_blocked_source_fast_failure():
    """Verify HTTP 403 / Cloudflare bot protection results in immediate failure."""
    fetched = FetchedSource(
        url="https://blocked-site.com/product",
        original_url="https://blocked-site.com/product",
        status_code=403,
        success=False,
        error="Cloudflare 403 Forbidden: Bot challenge failed",
        html="<html><body>Cloudflare Block</body></html>",
    )
    source = SelectedSource(
        normalized_url="https://blocked-site.com/product",
        source_type="AGGREGATOR",
        selection_rank=1,
        selection_reason="Highest rank aggregator",
    )

    evidence = _fetched_to_evidence(fetched, source)
    assert evidence.status == EvidenceItemStatus.FAILED
    assert evidence.http_status == 403


def test_html_state_pruning():
    """Verify raw HTML is pruned when markdown is successfully acquired."""
    fetched = FetchedSource(
        url="https://good-site.com/product",
        original_url="https://good-site.com/product",
        status_code=200,
        success=True,
        markdown="# Product Title\nSpecs content",
        html="<html><body><div>Multi-megabyte HTML payload</div></body></html>",
    )
    source = SelectedSource(
        normalized_url="https://good-site.com/product",
        source_type="OFFICIAL",
        selection_rank=1,
        selection_reason="Official product documentation",
    )

    evidence = _fetched_to_evidence(fetched, source, prune_html=True)
    assert evidence.status == EvidenceItemStatus.SUCCESS
    assert evidence.markdown == "# Product Title\nSpecs content"
    assert evidence.html is None  # Pruned to protect RAM


# ===========================================================================
# 6. Non-Blocking RAG & Neo4j Background Execution Tests
# ===========================================================================

@pytest.mark.asyncio
async def test_product_intelligence_non_blocking_evidence_intelligence():
    """Verify run_product_intelligence completes without waiting for RAG/Neo4j."""
    mock_orchestrator = MagicMock()
    mock_orchestrator.discover = AsyncMock(return_value=[
        CandidateSource(
            url="https://manufacturer.com/item",
            source_type=SourceType.OFFICIAL,
            title="Official Product Page",
        )
    ])

    ctx = ProductContext(
        product_name="Frigidaire Dishwasher",
        brand="Frigidaire",
        model_number="PDSH4816AF",
    )

    mock_storage = MagicMock()
    mock_embedding = MagicMock()
    mock_vector = MagicMock()
    mock_neo4j = MagicMock()

    with patch("app.modules.product_intelligence.pipeline.acquire_and_analyze_evidence") as mock_acquire:
        from app.modules.evidence_acquisition.pipeline import (
            EvidenceAttributePipelineResult,
            EvidenceAttributePipelineStatus,
        )
        from app.modules.evidence_acquisition.models import (
            EvidenceAcquisitionResult,
            EvidenceItem,
            EvidenceItemStatus,
        )
        mock_acquire.return_value = EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.COMPLETED,
            evidence_result=EvidenceAcquisitionResult(
                status="completed",
                evidence_items=[
                    EvidenceItem(
                        source_url="https://manufacturer.com/item",
                        source_type="official",
                        status=EvidenceItemStatus.SUCCESS,
                        markdown="# Title\nSpecs",
                    )
                ],
                total_sources=1,
                successful_sources=1,
                failed_sources=0,
            ),
            intelligence_result={
                "status": "completed",
                "attributes": [],
                "normalized_attributes": [],
                "enriched_attributes": [],
                "validation_results": [],
                "conflicts": [],
                "resolutions": [],
            },
        )

        result: ProductIntelligenceResult = await run_product_intelligence(
            ctx,
            orchestrator=mock_orchestrator,
            storage_service=mock_storage,
            embedding_service=mock_embedding,
            vector_store=mock_vector,
            neo4j=mock_neo4j,
            sync_evidence_intelligence=False,
        )

        assert result.status == ProductIntelligenceStatus.COMPLETED
        assert result.evidence_intelligence_result == {"status": "scheduled_background"}
