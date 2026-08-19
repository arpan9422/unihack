"""Live integration test for Source Discovery planner.

This test requires a working LLM connection and is only executed
when OLLAMA_RUN_INTEGRATION=1 is set.

Run with:
    OLLAMA_RUN_INTEGRATION=1 pytest tests/integration/test_source_discovery_planner_live.py -v
"""
import os
import pytest

from app.modules.source_discovery.models import ProductContext, SourceType
from app.modules.source_discovery.planner import DiscoveryPlanner
from app.modules.source_discovery.strategy import (
    DiscoveryPlan,
    QueryPriority,
    validate_discovery_plan,
)


# Skip all tests if integration is not enabled
pytestmark = pytest.mark.skipif(
    os.environ.get("OLLAMA_RUN_INTEGRATION", "0") != "1",
    reason="OLLAMA_RUN_INTEGRATION=1 not set",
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
async def test_planner_live_generates_valid_plan(product_context):
    """Planner should generate a valid DiscoveryPlan with real LLM."""
    planner = DiscoveryPlanner()

    plan = await planner.plan(product_context)

    # Verify plan structure
    assert isinstance(plan, DiscoveryPlan)
    assert len(plan.queries) >= 1
    assert len(plan.queries) <= 8  # MAX_QUERIES
    assert plan.max_sources >= 1
    assert plan.max_sources <= 20  # MAX_SOURCES_UPPER_BOUND
    assert len(plan.source_types) >= 1

    # Verify plan passes validation
    validate_discovery_plan(plan)


@pytest.mark.asyncio
async def test_planner_live_queries_use_product_context(product_context):
    """Generated queries should reference product information."""
    planner = DiscoveryPlanner()

    plan = await planner.plan(product_context)

    # At least one query should reference Apple or iPhone
    all_queries_text = " ".join(q.query.lower() for q in plan.queries)
    assert "apple" in all_queries_text or "iphone" in all_queries_text


@pytest.mark.asyncio
async def test_planner_live_source_types_valid(product_context):
    """All source types should be valid SourceType enum values."""
    planner = DiscoveryPlanner()

    plan = await planner.plan(product_context)

    for st in plan.source_types:
        assert isinstance(st, SourceType)


@pytest.mark.asyncio
async def test_planner_live_priorities_valid(product_context):
    """All query priorities should be valid QueryPriority enum values."""
    planner = DiscoveryPlanner()

    plan = await planner.plan(product_context)

    for query in plan.queries:
        assert isinstance(query.priority, QueryPriority)


@pytest.mark.asyncio
async def test_planner_live_official_preferred(product_context):
    """Official/documentation sources should be included."""
    planner = DiscoveryPlanner()

    plan = await planner.plan(product_context)

    # At least one source type should be OFFICIAL or DOCUMENTATION
    preferred_types = {SourceType.OFFICIAL, SourceType.DOCUMENTATION}
    assert any(st in preferred_types for st in plan.source_types)


@pytest.mark.asyncio
async def test_planner_live_no_web_acquisition(product_context):
    """Planner should not make any web acquisition calls."""
    planner = DiscoveryPlanner()

    # This test just verifies the planner completes without web acquisition errors
    plan = await planner.plan(product_context)
    assert isinstance(plan, DiscoveryPlan)
