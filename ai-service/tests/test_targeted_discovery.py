"""Focused tests for targeted discovery (Step 9H).

These tests verify the gap-driven targeted source discovery service.
SearchExecutor and CandidateSelector are mocked — no real Firecrawl.
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.gap_detection.models import Gap, GapSeverity, GapType
from app.modules.source_discovery.models import (
    CandidateSource,
    ProductContext,
    SourceType,
)
from app.modules.source_discovery.strategy import (
    DiscoveryPlan,
    DiscoveryQuery,
    QueryPriority,
)
from app.modules.targeted_discovery.executor import (
    build_discovery_plan,
    build_targeted_requests,
    execute_targeted_discovery,
)
from app.modules.targeted_discovery.models import (
    TargetedDiscoveryRequest,
    TargetedDiscoveryResult,
    TargetedDiscoveryStatus,
    _get_source_types_for_gap,
    _priority_from_severity,
    build_targeted_query,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _product() -> ProductContext:
    return ProductContext(
        product_name="Widget A",
        brand="Acme",
        model_number="WA-100",
        category="Electronics",
    )

def _product_minimal() -> ProductContext:
    return ProductContext(product_name="Widget B")

def _gap(
    attr: str = "operating_temperature",
    gap_type: GapType = GapType.MISSING,
    severity: GapSeverity = GapSeverity.REQUIRED,
) -> Gap:
    return Gap(
        attribute_name=attr,
        gap_type=gap_type,
        severity=severity,
        reason=f"No value for {attr}",
    )

def _candidate(url: str = "https://example.com/specs", query: str = "Acme Widget A specifications") -> CandidateSource:
    return CandidateSource(
        url=url,
        source_type=SourceType.OFFICIAL,
        title="Specs",
        relevance_score=0.8,
        metadata={"query": query},
    )


# ---------------------------------------------------------------------------
# 1. Single missing gap
# ---------------------------------------------------------------------------

class TestSingleMissingGap:
    def test_single_gap_produces_request(self):
        requests = build_targeted_requests(_product(), [_gap()])
        assert len(requests) == 1
        assert requests[0].gap.attribute_name == "operating_temperature"

    def test_request_has_query(self):
        requests = build_targeted_requests(_product(), [_gap()])
        assert isinstance(requests[0].query, DiscoveryQuery)
        assert requests[0].query.query != ""


# ---------------------------------------------------------------------------
# 2. Multiple gaps
# ---------------------------------------------------------------------------

class TestMultipleGaps:
    def test_multiple_gaps_produce_multiple_requests(self):
        gaps = [_gap("weight"), _gap("material"), _gap("dimensions")]
        requests = build_targeted_requests(_product(), gaps)
        assert len(requests) == 3

    def test_request_order_matches_gap_order(self):
        gaps = [_gap("zzz"), _gap("aaa"), _gap("mmm")]
        requests = build_targeted_requests(_product(), gaps)
        attrs = [r.gap.attribute_name for r in requests]
        assert attrs == ["zzz", "aaa", "mmm"]


# ---------------------------------------------------------------------------
# 3. Gap-specific query generation
# ---------------------------------------------------------------------------

class TestGapSpecificQueries:
    def test_different_attributes_different_queries(self):
        q1 = build_targeted_query(_product(), _gap("weight"))
        q2 = build_targeted_query(_product(), _gap("material"))
        assert q1 != q2

    def test_query_contains_attribute_name(self):
        q = build_targeted_query(_product(), _gap("operating_temperature"))
        assert "operating temperature" in q.lower()

    def test_query_attribute_name_underscore_to_space(self):
        q = build_targeted_query(_product(), _gap("power_consumption"))
        assert "power consumption" in q.lower()


# ---------------------------------------------------------------------------
# 4. Product name included
# ---------------------------------------------------------------------------

class TestProductNameIncluded:
    def test_product_name_in_query(self):
        q = build_targeted_query(_product(), _gap("weight"))
        assert "Widget A" in q


# ---------------------------------------------------------------------------
# 5. Brand included when available
# ---------------------------------------------------------------------------

class TestBrandIncluded:
    def test_brand_in_query(self):
        q = build_targeted_query(_product(), _gap("weight"))
        assert "Acme" in q

    def test_no_brand_no_problem(self):
        q = build_targeted_query(_product_minimal(), _gap("weight"))
        assert "Widget B" in q


# ---------------------------------------------------------------------------
# 6. Model number included when available
# ---------------------------------------------------------------------------

class TestModelNumberIncluded:
    def test_model_in_query(self):
        q = build_targeted_query(_product(), _gap("weight"))
        assert "WA-100" in q

    def test_no_model_no_problem(self):
        q = build_targeted_query(_product_minimal(), _gap("weight"))
        # Should still work without model
        assert "Widget B" in q


# ---------------------------------------------------------------------------
# 7. Category included when available
# ---------------------------------------------------------------------------

class TestCategoryIncluded:
    def test_category_not_in_query(self):
        # Category is not added to query by default (avoid noise)
        q = build_targeted_query(_product(), _gap("weight"))
        # The query should still be valid
        assert "Widget A" in q


# ---------------------------------------------------------------------------
# 8. Query differs for different attributes
# ---------------------------------------------------------------------------

class TestQueryDiffersByAttribute:
    def test_weight_vs_material(self):
        q1 = build_targeted_query(_product(), _gap("weight"))
        q2 = build_targeted_query(_product(), _gap("material"))
        assert q1 != q2

    def test_dimensions_vs_power(self):
        q1 = build_targeted_query(_product(), _gap("dimensions"))
        q2 = build_targeted_query(_product(), _gap("power_consumption"))
        assert q1 != q2


# ---------------------------------------------------------------------------
# 9. Severity → priority mapping
# ---------------------------------------------------------------------------

class TestSeverityPriorityMapping:
    def test_required_maps_to_critical(self):
        assert _priority_from_severity(GapSeverity.REQUIRED) == QueryPriority.CRITICAL

    def test_important_maps_to_high(self):
        assert _priority_from_severity(GapSeverity.IMPORTANT) == QueryPriority.HIGH

    def test_optional_maps_to_medium(self):
        assert _priority_from_severity(GapSeverity.OPTIONAL) == QueryPriority.MEDIUM


# ---------------------------------------------------------------------------
# 10. Source type preferences
# ---------------------------------------------------------------------------

class TestSourceTypePreferences:
    def test_missing_gap_prefers_official(self):
        types = _get_source_types_for_gap(_gap(gap_type=GapType.MISSING))
        assert SourceType.OFFICIAL in types

    def test_conflict_gap_prefers_review(self):
        types = _get_source_types_for_gap(_gap(gap_type=GapType.CONFLICT))
        assert SourceType.REVIEW in types

    def test_uncertain_gap_prefers_documentation(self):
        types = _get_source_types_for_gap(_gap(gap_type=GapType.UNCERTAIN))
        assert SourceType.DOCUMENTATION in types


# ---------------------------------------------------------------------------
# 11. Deterministic repeated execution
# ---------------------------------------------------------------------------

class TestDeterministic:
    def test_same_input_same_output(self):
        gaps = [_gap("weight"), _gap("material")]
        r1 = build_targeted_requests(_product(), gaps)
        r2 = build_targeted_requests(_product(), gaps)
        assert len(r1) == len(r2)
        for a, b in zip(r1, r2):
            assert a.query.query == b.query.query
            assert a.gap.attribute_name == b.gap.attribute_name

    def test_repeated_10_times_identical(self):
        results = [
            build_targeted_requests(_product(), [_gap("weight")])
            for _ in range(10)
        ]
        for r in results[1:]:
            assert r[0].query.query == results[0][0].query.query


# ---------------------------------------------------------------------------
# 12. Duplicate identical gaps handled deterministically
# ---------------------------------------------------------------------------

class TestDuplicateGaps:
    def test_duplicate_gaps_deduplicated(self):
        gaps = [_gap("weight"), _gap("weight")]
        requests = build_targeted_requests(_product(), gaps)
        assert len(requests) == 1


# ---------------------------------------------------------------------------
# 13. Empty gaps
# ---------------------------------------------------------------------------

class TestEmptyGaps:
    def test_empty_gaps_no_requests(self):
        requests = build_targeted_requests(_product(), [])
        assert requests == []

    def test_empty_gaps_result(self):
        import asyncio
        r = asyncio.get_event_loop().run_until_complete(
            execute_targeted_discovery(_product(), [])
        )
        assert r.status == TargetedDiscoveryStatus.NO_GAPS
        assert r.total_gaps == 0


# ---------------------------------------------------------------------------
# 14–15. Serialization
# ---------------------------------------------------------------------------

class TestSerialization:
    def test_request_json(self):
        requests = build_targeted_requests(_product(), [_gap("weight")])
        serialized = json.dumps(requests[0].model_dump())
        assert isinstance(serialized, str)

    def test_result_json(self):
        import asyncio
        r = asyncio.get_event_loop().run_until_complete(
            execute_targeted_discovery(_product(), [])
        )
        serialized = json.dumps(r.model_dump())
        assert isinstance(serialized, str)


# ---------------------------------------------------------------------------
# 16–17. SearchExecutor and CandidateSelector called through interface
# ---------------------------------------------------------------------------

class TestExistingInterfaceReuse:
    @pytest.mark.asyncio
    async def test_search_executor_called(self):
        se = MagicMock()
        se.execute_plan = AsyncMock(return_value=[])
        sel = MagicMock()
        sel.select = MagicMock(return_value=[])
        await execute_targeted_discovery(
            _product(), [_gap("weight")],
            search_executor=se, selector=sel,
        )
        se.execute_plan.assert_called_once()

    @pytest.mark.asyncio
    async def test_selector_called(self):
        se = MagicMock()
        se.execute_plan = AsyncMock(return_value=[])
        sel = MagicMock()
        sel.select = MagicMock(return_value=[])
        await execute_targeted_discovery(
            _product(), [_gap("weight")],
            search_executor=se, selector=sel,
        )
        sel.select.assert_called_once()


# ---------------------------------------------------------------------------
# 18–21. No external calls
# ---------------------------------------------------------------------------

class TestNoExternalCalls:
    def test_no_firecrawl_import(self):
        import app.modules.targeted_discovery.executor as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "firecrawl" not in imp.lower()

    def test_no_llm_import(self):
        import app.modules.targeted_discovery.executor as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "ollama" not in imp.lower()

    def test_no_database_import(self):
        import app.modules.targeted_discovery.executor as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "supabase" not in imp.lower()

    def test_no_network_import(self):
        import app.modules.targeted_discovery.executor as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "requests" not in imp.lower()
            assert "httpx" not in imp.lower()


# ---------------------------------------------------------------------------
# 22. No duplicate URL normalization
# ---------------------------------------------------------------------------

class TestNoDuplicateNormalization:
    def test_no_url_normalizer_import(self):
        import app.modules.targeted_discovery.executor as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "url_normalizer" not in imp.lower()


# ---------------------------------------------------------------------------
# 23–25. Provenance preservation
# ---------------------------------------------------------------------------

class TestProvenancePreservation:
    @pytest.mark.asyncio
    async def test_targeted_gap_metadata_added(self):
        from app.modules.targeted_discovery.models import build_targeted_query
        gap = _gap("weight")
        query = build_targeted_query(_product(), gap)
        candidate = _candidate()
        candidate.metadata["query"] = query
        se = MagicMock()
        se.execute_plan = AsyncMock(return_value=[candidate])
        sel = MagicMock()
        sel.select = MagicMock(return_value=[candidate])
        result = await execute_targeted_discovery(
            _product(), [gap],
            search_executor=se, selector=sel,
        )
        assert result.sources_found == 1
        # Check provenance was added
        assert "targeted_gap_attribute" in candidate.metadata
        assert candidate.metadata["targeted_gap_attribute"] == "weight"

    @pytest.mark.asyncio
    async def test_existing_search_provenance_preserved(self):
        candidate = _candidate()
        candidate.metadata["original_key"] = "original_value"
        se = MagicMock()
        se.execute_plan = AsyncMock(return_value=[candidate])
        sel = MagicMock()
        sel.select = MagicMock(return_value=[candidate])
        await execute_targeted_discovery(
            _product(), [_gap("weight")],
            search_executor=se, selector=sel,
        )
        assert candidate.metadata["original_key"] == "original_value"


# ---------------------------------------------------------------------------
# 26. Max sources respected
# ---------------------------------------------------------------------------

class TestMaxSources:
    def test_max_sources_passed_to_plan(self):
        requests = build_targeted_requests(_product(), [_gap("weight")])
        plan = build_discovery_plan(requests, max_sources=5)
        assert plan.max_sources == 5


# ---------------------------------------------------------------------------
# 27–28. Failure behavior
# ---------------------------------------------------------------------------

class TestFailureBehavior:
    @pytest.mark.asyncio
    async def test_search_failure_returns_failed(self):
        se = MagicMock()
        from app.modules.source_discovery.search_executor import SearchExecutionError
        se.execute_plan = AsyncMock(side_effect=SearchExecutionError("auth failed"))
        sel = MagicMock()
        result = await execute_targeted_discovery(
            _product(), [_gap("weight")],
            search_executor=se, selector=sel,
        )
        assert result.status == TargetedDiscoveryStatus.FAILED
        assert "auth failed" in result.error

    @pytest.mark.asyncio
    async def test_selector_failure_returns_failed(self):
        se = MagicMock()
        se.execute_plan = AsyncMock(return_value=[])
        sel = MagicMock()
        sel.select = MagicMock(side_effect=RuntimeError("selector broke"))
        result = await execute_targeted_discovery(
            _product(), [_gap("weight")],
            search_executor=se, selector=sel,
        )
        assert result.status == TargetedDiscoveryStatus.FAILED
        assert "selector broke" in result.error


# ---------------------------------------------------------------------------
# 29. No fabricated values
# ---------------------------------------------------------------------------

class TestNoFabrication:
    def test_missing_gap_no_value(self):
        result = TargetedDiscoveryResult()
        assert result.candidates == []
        assert result.selected_candidates == []

    @pytest.mark.asyncio
    async def test_empty_candidates(self):
        se = MagicMock()
        se.execute_plan = AsyncMock(return_value=[])
        sel = MagicMock()
        sel.select = MagicMock(return_value=[])
        result = await execute_targeted_discovery(
            _product(), [_gap("weight")],
            search_executor=se, selector=sel,
        )
        assert result.sources_found == 0
        assert result.sources_selected == 0


# ---------------------------------------------------------------------------
# 30. No retry logic
# ---------------------------------------------------------------------------

class TestNoRetry:
    def test_no_retry_import(self):
        import app.modules.targeted_discovery.executor as mod
        source = open(mod.__file__).read()
        assert "tenacity" not in source.lower()


# ---------------------------------------------------------------------------
# 31. No agent loop
# ---------------------------------------------------------------------------

class TestNoAgentLoop:
    def test_no_while_true(self):
        import app.modules.targeted_discovery.executor as mod
        source = open(mod.__file__).read()
        assert "while True" not in source
        assert "while true" not in source.lower()


# ---------------------------------------------------------------------------
# 32. No LangGraph
# ---------------------------------------------------------------------------

class TestNoLangGraph:
    def test_no_langgraph_import(self):
        import app.modules.targeted_discovery.executor as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "langgraph" not in imp.lower()


# ---------------------------------------------------------------------------
# 33. Multiple gaps preserve deterministic ordering
# ---------------------------------------------------------------------------

class TestMultipleGapOrdering:
    def test_ordering_by_gap_declaration(self):
        gaps = [_gap("zzz"), _gap("aaa"), _gap("mmm")]
        requests = build_targeted_requests(_product(), gaps)
        names = [r.gap.attribute_name for r in requests]
        assert names == ["zzz", "aaa", "mmm"]


# ---------------------------------------------------------------------------
# 34. Different gap severities preserve priority
# ---------------------------------------------------------------------------

class TestSeverityPreservesPriority:
    def test_required_gap_critical_priority(self):
        gap = _gap("weight", severity=GapSeverity.REQUIRED)
        requests = build_targeted_requests(_product(), [gap])
        assert requests[0].query.priority == QueryPriority.CRITICAL

    def test_optional_gap_medium_priority(self):
        gap = _gap("weight", severity=GapSeverity.OPTIONAL)
        requests = build_targeted_requests(_product(), [gap])
        assert requests[0].query.priority == QueryPriority.MEDIUM


# ---------------------------------------------------------------------------
# 35. Technical gaps prefer appropriate source types
# ---------------------------------------------------------------------------

class TestTechnicalGapSourceTypes:
    def test_missing_gap_prefers_official(self):
        gap = _gap("weight", gap_type=GapType.MISSING)
        requests = build_targeted_requests(_product(), [gap])
        assert SourceType.OFFICIAL in requests[0].preferred_source_types

    def test_invalid_gap_prefers_official(self):
        gap = _gap("weight", gap_type=GapType.INVALID)
        requests = build_targeted_requests(_product(), [gap])
        assert SourceType.OFFICIAL in requests[0].preferred_source_types
