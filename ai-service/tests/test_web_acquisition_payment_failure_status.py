"""Focused regression tests for payment/infrastructure failure status.

Verifies that WebAcquisitionAPIError (systemic) is treated as a systemic
error, not silently swallowed, and produces FAILED status instead of
COMPLETED with null error.

This mirrors the historical Firecrawl payment-failure bug (HTTP 402 / lack
of credits) which was silently converted into successful empty results.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.modules.source_discovery.models import ProductContext
from app.services.web_acquisition.errors import WebAcquisitionAPIError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_product_context() -> ProductContext:
    return ProductContext(
        product_name="Test Pump CR15",
        brand="Grundfos",
        manufacturer="Grundfos",
        model_number="CR15 A8",
        category="Pump",
    )


def _make_plan():
    from app.modules.source_discovery.models import SourceType
    from app.modules.source_discovery.strategy import DiscoveryPlan, DiscoveryQuery, QueryPriority
    return DiscoveryPlan(
        queries=[
            DiscoveryQuery(
                query="Grundfos CR15 A8",
                priority=QueryPriority.HIGH,
                source_types=[SourceType.OFFICIAL],
            )
        ],
        source_types=[SourceType.OFFICIAL],
        max_sources=10,
    )


def _api_error():
    return WebAcquisitionAPIError(
        "HTTP 402: Payment Required: Insufficient credits"
    )


# ---------------------------------------------------------------------------
# Test 1: SearchExecutor treats WebAcquisitionAPIError as systemic
# ---------------------------------------------------------------------------


class TestSearchExecutorWebAcquisitionAPIError:
    """Verify WebAcquisitionAPIError stops execution, not swallowed."""

    @pytest.mark.asyncio
    async def test_api_error_raises_search_execution_error(self):
        """WebAcquisitionAPIError is wrapped in SearchExecutionError."""
        from app.modules.source_discovery.search_executor import (
            SearchExecutionError,
            SearchExecutor,
        )

        mock_trail = AsyncMock()
        mock_trail.search.side_effect = _api_error()

        executor = SearchExecutor(trail_search=mock_trail)
        plan = _make_plan()

        with pytest.raises(SearchExecutionError, match="Systemic error"):
            await executor.execute_plan(plan)

    @pytest.mark.asyncio
    async def test_api_error_stops_all_queries(self):
        """WebAcquisitionAPIError on first query stops remaining queries."""
        from app.modules.source_discovery.search_executor import (
            SearchExecutionError,
            SearchExecutor,
        )

        mock_trail = AsyncMock()
        mock_trail.search.side_effect = _api_error()

        executor = SearchExecutor(trail_search=mock_trail)
        plan = _make_plan()

        with pytest.raises(SearchExecutionError):
            await executor.execute_plan(plan)

        # search was called only once (first query), then stopped
        assert mock_trail.search.call_count == 1

    @pytest.mark.asyncio
    async def test_api_error_preserves_original_error(self):
        """SearchExecutionError preserves the original WebAcquisitionAPIError."""
        from app.modules.source_discovery.search_executor import (
            SearchExecutionError,
            SearchExecutor,
        )

        mock_trail = AsyncMock()
        original = _api_error()
        mock_trail.search.side_effect = original

        executor = SearchExecutor(trail_search=mock_trail)

        with pytest.raises(SearchExecutionError) as exc_info:
            await executor.execute_plan(_make_plan())

        assert exc_info.value.__cause__ is original


# ---------------------------------------------------------------------------
# Test 2: Orchestrator propagates SearchExecutionError
# ---------------------------------------------------------------------------


class TestOrchestratorPropagatesSearchError:
    """Verify orchestrator does not swallow SearchExecutionError."""

    @pytest.mark.asyncio
    async def test_orchestrator_raises_on_search_failure(self):
        """SourceDiscoveryOrchestrator.discover() raises on search failure."""
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator
        from app.modules.source_discovery.search_executor import SearchExecutionError

        mock_planner = AsyncMock()
        mock_planner.plan.return_value = _make_plan()
        mock_search = AsyncMock()
        mock_search.execute_plan.side_effect = SearchExecutionError("Systemic error: Payment Required")

        orch = SourceDiscoveryOrchestrator(
            planner=mock_planner,
            search_executor=mock_search,
        )

        with pytest.raises(SearchExecutionError, match="Systemic error"):
            await orch.discover(_make_product_context())


# ---------------------------------------------------------------------------
# Test 3: PI pipeline returns FAILED on source discovery failure
# ---------------------------------------------------------------------------


class TestPIPipelineFailedOnDiscoveryError:
    """Verify run_product_intelligence returns FAILED when discover() raises."""

    @pytest.mark.asyncio
    async def test_pipeline_returns_failed_on_discovery_error(self):
        """run_product_intelligence returns FAILED status when discover raises."""
        from app.modules.product_intelligence.pipeline import (
            ProductIntelligenceStatus,
            run_product_intelligence,
        )
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        mock_orchestrator = AsyncMock(spec=SourceDiscoveryOrchestrator)
        mock_orchestrator.discover.side_effect = Exception("Systemic error: Payment Required")

        result = await run_product_intelligence(
            _make_product_context(),
            orchestrator=mock_orchestrator,
        )

        assert result.status == ProductIntelligenceStatus.FAILED
        assert result.error is not None
        assert "Systemic error" in result.error or "Payment Required" in result.error

    @pytest.mark.asyncio
    async def test_pipeline_error_is_not_null(self):
        """FAILED pipeline always has a non-null error message."""
        from app.modules.product_intelligence.pipeline import (
            ProductIntelligenceStatus,
            run_product_intelligence,
        )
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        mock_orchestrator = AsyncMock(spec=SourceDiscoveryOrchestrator)
        mock_orchestrator.discover.side_effect = Exception("Payment Required")

        result = await run_product_intelligence(
            _make_product_context(),
            orchestrator=mock_orchestrator,
        )

        assert result.status == ProductIntelligenceStatus.FAILED
        assert result.error is not None
        assert len(result.error) > 0


# ---------------------------------------------------------------------------
# Test 4: Empty sources without error is still COMPLETED (backward compat)
# ---------------------------------------------------------------------------


class TestEmptySourcesIsCompleted:
    """Verify empty sources without exception is still COMPLETED."""

    @pytest.mark.asyncio
    async def test_empty_discover_returns_completed(self):
        """discover() returning [] (no exception) → COMPLETED."""
        from app.modules.product_intelligence.pipeline import (
            ProductIntelligenceStatus,
            run_product_intelligence,
        )
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        mock_orchestrator = AsyncMock(spec=SourceDiscoveryOrchestrator)
        mock_orchestrator.discover.return_value = []  # No exception, just empty

        result = await run_product_intelligence(
            _make_product_context(),
            orchestrator=mock_orchestrator,
        )

        assert result.status == ProductIntelligenceStatus.COMPLETED
        assert result.error is None
        assert result.selected_sources == []


# ---------------------------------------------------------------------------
# Test 5: Payment error through full PI path with mocked TrailSearch
# ---------------------------------------------------------------------------


class TestPaymentErrorFullPath:
    """End-to-end mocked test: WebAcquisitionAPIError → SearchExecutionError → FAILED."""

    @pytest.mark.asyncio
    async def test_payment_error_produces_failed_status(self):
        """WebAcquisitionAPIError in search → FAILED pipeline status."""
        from app.modules.product_intelligence.pipeline import (
            ProductIntelligenceStatus,
            run_product_intelligence,
        )
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator
        from app.modules.source_discovery.search_executor import SearchExecutionError

        # Build real orchestrator with mocked planner and search
        mock_planner = AsyncMock()
        mock_planner.plan.return_value = _make_plan()
        mock_search = AsyncMock()
        mock_search.execute_plan.side_effect = SearchExecutionError(
            "Systemic error executing query 'Grundfos CR15 A8': "
            "WebAcquisitionAPIError: HTTP 402: Payment Required: Insufficient credits"
        )
        mock_selector = MagicMock()
        mock_selector.select.return_value = []

        orch = SourceDiscoveryOrchestrator(
            planner=mock_planner,
            search_executor=mock_search,
            selector=mock_selector,
        )

        result = await run_product_intelligence(
            _make_product_context(),
            orchestrator=orch,
        )

        assert result.status == ProductIntelligenceStatus.FAILED
        assert result.error is not None
        assert "Payment Required" in result.error or "Systemic error" in result.error
        assert result.selected_sources == []

    @pytest.mark.asyncio
    async def test_payment_error_no_fabricated_sources(self):
        """FAILED pipeline does not fabricate sources or attributes."""
        from app.modules.product_intelligence.pipeline import run_product_intelligence
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator
        from app.modules.source_discovery.search_executor import SearchExecutionError

        mock_planner = AsyncMock()
        mock_planner.plan.return_value = _make_plan()
        mock_search = AsyncMock()
        mock_search.execute_plan.side_effect = SearchExecutionError("Systemic error")
        mock_selector = MagicMock()
        mock_selector.select.return_value = []

        orch = SourceDiscoveryOrchestrator(
            planner=mock_planner,
            search_executor=mock_search,
            selector=mock_selector,
        )

        result = await run_product_intelligence(
            _make_product_context(),
            orchestrator=orch,
        )

        assert result.selected_sources == []
        assert result.evidence_result is None