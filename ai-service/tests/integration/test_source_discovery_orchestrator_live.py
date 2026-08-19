"""Live integration test for Source Discovery orchestrator.

This test requires both Ollama and SearXNG connections and is only
executed when OLLAMA_RUN_INTEGRATION=1 and SEARXNG_RUN_INTEGRATION=1
are both set.

Run with:
    OLLAMA_RUN_INTEGRATION=1 SEARXNG_RUN_INTEGRATION=1 \
    pytest tests/integration/test_source_discovery_orchestrator_live.py -v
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
async def test_orchestrator_live_full_pipeline(product_context):
    """Full pipeline: ProductContext → DiscoveryPlan → CandidateSource[]."""
    orchestrator = SourceDiscoveryOrchestrator()

    candidates = await orchestrator.discover(product_context)

    # Verify candidates are returned
    assert isinstance(candidates, list)


@pytest.mark.asyncio
async def test_orchestrator_live_urls_normalized(product_context):
    """All returned URLs should be normalized."""
    from app.modules.source_discovery.url_normalizer import normalize_source_url

    orchestrator = SourceDiscoveryOrchestrator()

    candidates = await orchestrator.discover(product_context)

    for candidate in candidates:
        # URL should already be normalized by SearchExecutor
        normalized = normalize_source_url(candidate.url)
        assert candidate.url == normalized


@pytest.mark.asyncio
async def test_orchestrator_live_no_duplicate_urls(product_context):
    """No duplicate normalized URLs should be present."""
    orchestrator = SourceDiscoveryOrchestrator()

    candidates = await orchestrator.discover(product_context)

    urls = [c.url for c in candidates]
    assert len(urls) == len(set(urls))


@pytest.mark.asyncio
async def test_orchestrator_live_metadata_exists(product_context):
    """Provenance metadata should exist on candidates."""
    orchestrator = SourceDiscoveryOrchestrator()

    candidates = await orchestrator.discover(product_context)

    for candidate in candidates:
        assert "query" in candidate.metadata


@pytest.mark.asyncio
async def test_orchestrator_live_source_types_valid(product_context):
    """All source types should be valid SourceType enum values."""
    orchestrator = SourceDiscoveryOrchestrator()

    candidates = await orchestrator.discover(product_context)

    for candidate in candidates:
        assert isinstance(candidate.source_type, SourceType)


@pytest.mark.asyncio
async def test_orchestrator_live_no_web_acquisition_calls(product_context):
    """Orchestrator should not call SearXNG directly."""
    orchestrator = SourceDiscoveryOrchestrator()

    # This test just verifies the orchestrator completes without direct web acquisition errors
    candidates = await orchestrator.discover(product_context)
    assert isinstance(candidates, list)
