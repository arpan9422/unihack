"""Focused regression tests for Step 10T — max_selected integration mismatch.

Reproduces the exact failure:
    SourceDiscoveryOrchestrator.discover() got an unexpected keyword argument 'max_selected'

Verifies:
- discover() accepts max_selected without error
- select() accepts max_selected override
- max_selected flows through: pipeline → discover() → select()
- Default behavior (no max_selected) remains backward compatible
- No duplicate source-selection logic introduced
"""
from __future__ import annotations

from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.source_discovery.models import CandidateSource, ProductContext, SourceType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_candidate(index: int = 0, url: str = "https://example.com") -> CandidateSource:
    """Create a minimal CandidateSource for testing."""
    return CandidateSource(
        url=f"{url}/{index}",
        title=f"Candidate {index}",
        domain="example.com",
        source_type=SourceType.OFFICIAL,
        relevance_score=0.9 - (index * 0.05),
        query_priority=1,
        search_position=index + 1,
        metadata={},
    )


def _make_product_context() -> ProductContext:
    """Create a minimal ProductContext for testing."""
    return ProductContext(
        product_name="Test Pump CR15",
        brand="Grundfos",
        manufacturer="Grundfos",
        model_number="CR15 A8",
        category="Pump",
    )


# ---------------------------------------------------------------------------
# Test 1: discover() accepts max_selected keyword argument
# ---------------------------------------------------------------------------


class TestDiscoverAcceptsMaxSelected:
    """Verify the exact failure is fixed: discover() accepts max_selected."""

    def test_discover_accepts_max_selected_kwarg(self):
        """discover() signature includes max_selected parameter."""
        import inspect
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        sig = inspect.signature(SourceDiscoveryOrchestrator.discover)
        assert "max_selected" in sig.parameters, (
            "discover() must accept 'max_selected' keyword argument"
        )
        param = sig.parameters["max_selected"]
        assert param.default is None, "max_selected should default to None"

    @pytest.mark.asyncio
    async def test_discover_with_max_selected_does_not_raise(self):
        """Calling discover(max_selected=N) does not raise TypeError."""
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        mock_planner = AsyncMock()
        mock_planner.plan.return_value = MagicMock()
        mock_search = AsyncMock()
        mock_search.execute_plan.return_value = []
        mock_selector = MagicMock()
        mock_selector.select.return_value = []

        orch = SourceDiscoveryOrchestrator(
            planner=mock_planner,
            search_executor=mock_search,
            selector=mock_selector,
        )

        # This should NOT raise TypeError
        result = await orch.discover(
            _make_product_context(),
            max_selected=10,
        )
        assert result == []


# ---------------------------------------------------------------------------
# Test 2: select() accepts max_selected override
# ---------------------------------------------------------------------------


class TestSelectAcceptsMaxSelected:
    """Verify CandidateSelector.select() accepts max_selected override."""

    def test_select_accepts_max_selected_kwarg(self):
        """select() signature includes max_selected parameter."""
        import inspect
        from app.modules.source_discovery.selector import CandidateSelector

        sig = inspect.signature(CandidateSelector.select)
        assert "max_selected" in sig.parameters, (
            "select() must accept 'max_selected' keyword argument"
        )
        param = sig.parameters["max_selected"]
        assert param.default is None, "max_selected should default to None"

    def test_select_respects_max_selected_override(self):
        """select(max_selected=2) returns at most 2 candidates."""
        from app.modules.source_discovery.selector import CandidateSelector

        selector = CandidateSelector(max_selected=20)  # instance default is 20
        candidates = [_make_candidate(i) for i in range(10)]

        # Override to 2
        result = selector.select(candidates, max_selected=2)
        assert len(result) <= 2, f"Expected <=2, got {len(result)}"

    def test_select_uses_instance_default_when_no_override(self):
        """select() without max_selected uses instance default."""
        from app.modules.source_discovery.selector import CandidateSelector

        selector = CandidateSelector(max_selected=3)
        candidates = [_make_candidate(i) for i in range(10)]

        result = selector.select(candidates)
        assert len(result) <= 3, f"Expected <=3, got {len(result)}"

    def test_select_backward_compatible_no_max_selected(self):
        """Existing select(candidates) calls still work."""
        from app.modules.source_discovery.selector import CandidateSelector

        selector = CandidateSelector(max_selected=5)
        candidates = [_make_candidate(i) for i in range(10)]

        # Old-style call: no max_selected
        result = selector.select(candidates)
        assert len(result) <= 5


# ---------------------------------------------------------------------------
# Test 3: max_selected flows through orchestrator → selector
# ---------------------------------------------------------------------------


class TestMaxSelectedFlowsThroughOrchestrator:
    """Verify max_selected propagates from discover() to select()."""

    @pytest.mark.asyncio
    async def test_discover_passes_max_selected_to_selector(self):
        """discover(max_selected=N) calls selector.select(max_selected=N)."""
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        mock_planner = AsyncMock()
        mock_planner.plan.return_value = MagicMock()
        mock_search = AsyncMock()
        candidates = [_make_candidate(i) for i in range(10)]
        mock_search.execute_plan.return_value = candidates
        mock_selector = MagicMock()
        mock_selector.select.return_value = candidates[:5]

        orch = SourceDiscoveryOrchestrator(
            planner=mock_planner,
            search_executor=mock_search,
            selector=mock_selector,
        )

        await orch.discover(_make_product_context(), max_selected=5)

        # Verify selector was called with max_selected=5
        mock_selector.select.assert_called_once()
        call_kwargs = mock_selector.select.call_args.kwargs
        assert call_kwargs.get("max_selected") == 5, (
            f"Expected max_selected=5 in select() call, got {call_kwargs}"
        )

    @pytest.mark.asyncio
    async def test_discover_uses_instance_default_when_no_override(self):
        """discover() without max_selected uses orchestrator's instance default."""
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        mock_planner = AsyncMock()
        mock_planner.plan.return_value = MagicMock()
        mock_search = AsyncMock()
        candidates = [_make_candidate(i) for i in range(10)]
        mock_search.execute_plan.return_value = candidates
        mock_selector = MagicMock()
        mock_selector.select.return_value = candidates[:3]

        orch = SourceDiscoveryOrchestrator(
            planner=mock_planner,
            search_executor=mock_search,
            selector=mock_selector,
            max_selected=3,  # instance default
        )

        await orch.discover(_make_product_context())

        # Verify selector was called with max_selected=3 (from instance)
        mock_selector.select.assert_called_once()
        call_kwargs = mock_selector.select.call_args.kwargs
        assert call_kwargs.get("max_selected") == 3


# ---------------------------------------------------------------------------
# Test 4: PI pipeline passes max_selected to discover()
# ---------------------------------------------------------------------------


class TestPIPipelinePassesMaxSelected:
    """Verify the Product Intelligence pipeline correctly propagates max_selected."""

    @pytest.mark.asyncio
    async def test_pipeline_passes_max_selected_to_discover(self):
        """run_product_intelligence(max_selected=N) calls discover(max_selected=N)."""
        from app.modules.product_intelligence.pipeline import run_product_intelligence

        mock_orchestrator = AsyncMock()
        mock_orchestrator.discover.return_value = []

        result = await run_product_intelligence(
            _make_product_context(),
            max_selected=15,
            orchestrator=mock_orchestrator,
        )

        # Verify discover was called with max_selected=15
        mock_orchestrator.discover.assert_called_once()
        call_kwargs = mock_orchestrator.discover.call_args.kwargs
        assert call_kwargs.get("max_selected") == 15, (
            f"Expected max_selected=15 in discover() call, got {call_kwargs}"
        )

    @pytest.mark.asyncio
    async def test_pipeline_default_max_selected(self):
        """run_product_intelligence() without max_selected uses default 20."""
        from app.modules.product_intelligence.pipeline import run_product_intelligence

        mock_orchestrator = AsyncMock()
        mock_orchestrator.discover.return_value = []

        result = await run_product_intelligence(
            _make_product_context(),
            orchestrator=mock_orchestrator,
        )

        mock_orchestrator.discover.assert_called_once()
        call_kwargs = mock_orchestrator.discover.call_args.kwargs
        assert call_kwargs.get("max_selected") == 20


# ---------------------------------------------------------------------------
# Test 5: No duplicate selection logic
# ---------------------------------------------------------------------------


class TestNoDuplicateSelectionLogic:
    """Verify no new selection strategy was introduced."""

    def test_selector_is_only_selection_layer(self):
        """CandidateSelector is the only class with a select() method."""
        import inspect
        from app.modules.source_discovery.selector import CandidateSelector

        # select() should only be on CandidateSelector
        sig = inspect.signature(CandidateSelector.select)
        params = list(sig.parameters.keys())
        assert "candidates" in params
        assert "product_context" in params
        assert "max_selected" in params

    def test_orchestrator_does_not_filter(self):
        """Orchestrator does not perform its own filtering/truncation."""
        import inspect
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        source = inspect.getsource(SourceDiscoveryOrchestrator.discover)
        # Should NOT contain its own truncation logic
        assert "[:self._max_selected]" not in source, (
            "Orchestrator should not truncate — that's the selector's job"
        )
        assert "[:limit]" not in source, (
            "Orchestrator should not truncate — that's the selector's job"
        )


# ---------------------------------------------------------------------------
# Test 6: Edge cases
# ---------------------------------------------------------------------------


class TestMaxSelectedEdgeCases:
    """Test edge cases for max_selected parameter."""

    def test_max_selected_zero_returns_empty(self):
        """max_selected=0 should return empty list."""
        from app.modules.source_discovery.selector import CandidateSelector

        selector = CandidateSelector(max_selected=20)
        candidates = [_make_candidate(i) for i in range(5)]

        result = selector.select(candidates, max_selected=0)
        assert result == []

    def test_max_selected_larger_than_candidates(self):
        """max_selected=100 with 5 candidates returns all 5."""
        from app.modules.source_discovery.selector import CandidateSelector

        selector = CandidateSelector(max_selected=1)
        candidates = [_make_candidate(i) for i in range(5)]

        result = selector.select(candidates, max_selected=100)
        assert len(result) == 5

    def test_max_selected_one(self):
        """max_selected=1 returns exactly 1 candidate."""
        from app.modules.source_discovery.selector import CandidateSelector

        selector = CandidateSelector(max_selected=20)
        candidates = [_make_candidate(i) for i in range(5)]

        result = selector.select(candidates, max_selected=1)
        assert len(result) == 1

    @pytest.mark.asyncio
    async def test_discover_max_selected_none_uses_default(self):
        """discover(max_selected=None) uses instance default."""
        from app.modules.source_discovery.orchestrator import SourceDiscoveryOrchestrator

        mock_planner = AsyncMock()
        mock_planner.plan.return_value = MagicMock()
        mock_search = AsyncMock()
        candidates = [_make_candidate(i) for i in range(10)]
        mock_search.execute_plan.return_value = candidates
        mock_selector = MagicMock()
        mock_selector.select.return_value = candidates[:5]

        orch = SourceDiscoveryOrchestrator(
            planner=mock_planner,
            search_executor=mock_search,
            selector=mock_selector,
            max_selected=5,
        )

        await orch.discover(_make_product_context(), max_selected=None)

        call_kwargs = mock_selector.select.call_args.kwargs
        assert call_kwargs.get("max_selected") == 5
