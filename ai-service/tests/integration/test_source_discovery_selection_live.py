"""Live integration test for Source Discovery selection pipeline.

This test requires both Ollama and SearXNG connections and is only
executed when OLLAMA_RUN_INTEGRATION=1 and SEARXNG_RUN_INTEGRATION=1
are both set.

Run with:
    OLLAMA_RUN_INTEGRATION=1 SEARXNG_RUN_INTEGRATION=1 \
    pytest tests/integration/test_source_discovery_selection_live.py -v
"""
import os
import pytest

from app.modules.source_discovery.models import ProductContext, SourceType
from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator
from app.modules.source_discovery.strategy import validate_discovery_plan


# Skip all tests if integration is not enabled
pytestmark = pytest.mark.skipif(
    os.environ.get("OLLAMA_RUN_INTEGRATION", "0") != "1"
    or os.environ.get("SEARXNG_RUN_INTEGRATION", "0") != "1",
    reason="OLLAMA_RUN_INTEGRATION=1 and SEARXNG_RUN_INTEGRATION=1 not set",
)


@pytest.fixture
def product_context():
    """Realistic product context for testing."""
    return ProductContext(
        product_name="iPhone 15 Pro",
        brand="Apple",
        manufacturer="Apple Inc.",
        model_number="A2848",
        category="Smartphone",
        description="6.1-inch display, A17 Pro chip, 48MP camera system",
    )


@pytest.mark.asyncio
async def test_selection_live_full_pipeline(product_context):
    """Full pipeline: ProductContext → DiscoveryPlan → SearchExecutor → CandidateSelector."""
    orchestrator = SourceDiscoveryOrchestrator()

    selected = await orchestrator.discover(product_context)

    # Verify selected sources are returned
    assert isinstance(selected, list)


@pytest.mark.asyncio
async def test_selection_live_selected_count_valid(product_context):
    """Selected count should be <= max_selected."""
    orchestrator = SourceDiscoveryOrchestrator(max_selected=10)

    selected = await orchestrator.discover(product_context)

    assert len(selected) <= 10


@pytest.mark.asyncio
async def test_selection_live_selection_rank_exists(product_context):
    """selection_rank should exist on selected sources."""
    orchestrator = SourceDiscoveryOrchestrator()

    selected = await orchestrator.discover(product_context)

    for source in selected:
        assert "selection_rank" in source.metadata


@pytest.mark.asyncio
async def test_selection_live_selection_reason_exists(product_context):
    """selection_reason should exist on selected sources."""
    orchestrator = SourceDiscoveryOrchestrator()

    selected = await orchestrator.discover(product_context)

    for source in selected:
        assert "selection_reason" in source.metadata


@pytest.mark.asyncio
async def test_selection_live_search_provenance_exists(product_context):
    """Search provenance should exist on selected sources."""
    orchestrator = SourceDiscoveryOrchestrator()

    selected = await orchestrator.discover(product_context)

    for source in selected:
        assert "query" in source.metadata


@pytest.mark.asyncio
async def test_selection_live_urls_normalized(product_context):
    """All returned URLs should be normalized."""
    from app.modules.source_discovery.url_normalizer import normalize_source_url

    orchestrator = SourceDiscoveryOrchestrator()

    selected = await orchestrator.discover(product_context)

    for source in selected:
        normalized = normalize_source_url(source.url)
        assert source.url == normalized


@pytest.mark.asyncio
async def test_selection_live_no_duplicate_urls(product_context):
    """No duplicate normalized URLs should be present."""
    orchestrator = SourceDiscoveryOrchestrator()

    selected = await orchestrator.discover(product_context)

    urls = [s.url for s in selected]
    assert len(urls) == len(set(urls))


@pytest.mark.asyncio
async def test_selection_live_source_types_valid(product_context):
    """All source types should be valid SourceType enum values."""
    orchestrator = SourceDiscoveryOrchestrator()

    selected = await orchestrator.discover(product_context)

    for source in selected:
        assert isinstance(source.source_type, SourceType)
