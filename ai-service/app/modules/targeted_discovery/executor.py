"""Targeted Discovery executor.

Converts detected gaps into targeted search queries, builds a
DiscoveryPlan, and executes it through the existing SearchExecutor
and CandidateSelector.

This module does NOT:
- Call the web acquisition service directly
- Call LLM directly
- Implement search logic
- Implement selection logic
- Create new search APIs
- Modify existing source discovery modules
"""
from __future__ import annotations

import logging
from typing import Dict, List, Optional

from app.modules.gap_detection.models import Gap
from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.modules.source_discovery.search_executor import (
    SearchExecutionError,
    SearchExecutor,
    get_search_executor,
)
from app.modules.source_discovery.selector import (
    CandidateSelector,
    get_candidate_selector,
)
from app.modules.source_discovery.strategy import (
    DiscoveryPlan,
    DiscoveryQuery,
    validate_discovery_plan,
)
from app.modules.targeted_discovery.models import (
    TargetedDiscoveryRequest,
    TargetedDiscoveryResult,
    TargetedDiscoveryStatus,
    _get_source_types_for_gap,
    _priority_from_severity,
    build_targeted_query,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class TargetedDiscoveryError(Exception):
    """Base exception for targeted discovery errors."""


# ---------------------------------------------------------------------------
# Request generation
# ---------------------------------------------------------------------------

def build_targeted_requests(
    product_context: ProductContext,
    gaps: List[Gap],
) -> List[TargetedDiscoveryRequest]:
    """Build targeted discovery requests from detected gaps.

    Each gap produces one request with a gap-specific query.
    Requests are ordered by gap declaration order (deterministic).

    Args:
        product_context: Product information.
        gaps: Detected attribute gaps.

    Returns:
        List of TargetedDiscoveryRequest objects.
    """
    requests: List[TargetedDiscoveryRequest] = []
    seen_queries: set[str] = set()

    for gap in gaps:
        query_text = build_targeted_query(product_context, gap)

        # Deduplicate identical queries
        if query_text in seen_queries:
            continue
        seen_queries.add(query_text)

        priority = _priority_from_severity(gap.severity)
        source_types = _get_source_types_for_gap(gap)

        # Primary source type for the query
        primary_source_type = source_types[0] if source_types else None

        query = DiscoveryQuery(
            query=query_text,
            source_type=primary_source_type,
            purpose=f"Targeted search for {gap.gap_type.value} attribute: {gap.attribute_name}",
            priority=priority,
        )

        purpose = (
            f"Gap-driven search for '{gap.attribute_name}' "
            f"({gap.gap_type.value}, severity={gap.severity.value}): {gap.reason}"
        )

        requests.append(TargetedDiscoveryRequest(
            gap=gap,
            query=query,
            purpose=purpose,
            preferred_source_types=source_types,
        ))

    return requests


# ---------------------------------------------------------------------------
# Plan construction
# ---------------------------------------------------------------------------

def build_discovery_plan(
    requests: List[TargetedDiscoveryRequest],
    max_sources: int = 20,
) -> DiscoveryPlan:
    """Build a DiscoveryPlan from targeted requests.

    Collects all source type preferences across requests and builds
    a unified plan.

    Args:
        requests: Generated targeted discovery requests.
        max_sources: Maximum sources to discover.

    Returns:
        A validated DiscoveryPlan.
    """
    # Limit to at most 2 targeted queries to avoid search explosion and keep latency under 60s
    queries = [r.query for r in requests][:2]

    # Collect all preferred source types across requests
    all_source_types: set = set()
    for r in requests:
        all_source_types.update(r.preferred_source_types)

    # Ensure at least OFFICIAL and DOCUMENTATION
    from app.modules.source_discovery.models import SourceType
    if not all_source_types:
        all_source_types = {SourceType.OFFICIAL, SourceType.DOCUMENTATION}

    source_types = sorted(all_source_types, key=lambda st: st.value)

    plan = DiscoveryPlan(
        queries=queries,
        max_sources=max_sources,
        source_types=source_types,
        rationale="Targeted gap-driven discovery for missing/uncertain/invalid/conflicting attributes",
    )

    # Validate
    validate_discovery_plan(plan)

    return plan


# ---------------------------------------------------------------------------
# Executor
# ---------------------------------------------------------------------------

async def execute_targeted_discovery(
    product_context: ProductContext,
    gaps: List[Gap],
    *,
    max_sources: int = 20,
    search_executor: Optional[SearchExecutor] = None,
    selector: Optional[CandidateSelector] = None,
) -> TargetedDiscoveryResult:
    """Execute targeted discovery for detected gaps.

    Flow:
    1. Build targeted requests from gaps
    2. Build DiscoveryPlan from requests
    3. Execute plan through SearchExecutor
    4. Select candidates through CandidateSelector
    5. Return TargetedDiscoveryResult

    Args:
        product_context: Product information.
        gaps: Detected attribute gaps.
        max_sources: Maximum sources to discover.
        search_executor: Optional SearchExecutor (for testing).
        selector: Optional CandidateSelector (for testing).

    Returns:
        TargetedDiscoveryResult with discovered sources.
    """
    total_gaps = len(gaps)

    # Empty gaps: return valid empty result
    if not gaps:
        return TargetedDiscoveryResult(
            status=TargetedDiscoveryStatus.NO_GAPS,
            total_gaps=0,
            gaps_attempted=0,
            sources_found=0,
            sources_selected=0,
        )

    # Step 1: Build targeted requests
    requests = build_targeted_requests(product_context, gaps)

    if not requests:
        return TargetedDiscoveryResult(
            status=TargetedDiscoveryStatus.NO_GAPS,
            requests=[],
            total_gaps=total_gaps,
            gaps_attempted=0,
            sources_found=0,
            sources_selected=0,
        )

    # Step 2: Build DiscoveryPlan
    try:
        plan = build_discovery_plan(requests, max_sources=max_sources)
    except Exception as exc:
        return TargetedDiscoveryResult(
            status=TargetedDiscoveryStatus.FAILED,
            requests=requests,
            total_gaps=total_gaps,
            gaps_attempted=len(requests),
            error=f"Plan construction failed: {exc}",
        )

    # Step 3: Execute plan through SearchExecutor
    se = search_executor or get_search_executor()
    try:
        raw_candidates = await se.execute_plan(plan)
    except SearchExecutionError as exc:
        return TargetedDiscoveryResult(
            status=TargetedDiscoveryStatus.FAILED,
            requests=requests,
            discovery_plan=plan,
            total_gaps=total_gaps,
            gaps_attempted=len(requests),
            error=f"Search execution failed: {exc}",
        )
    except Exception as exc:
        return TargetedDiscoveryResult(
            status=TargetedDiscoveryStatus.FAILED,
            requests=requests,
            discovery_plan=plan,
            total_gaps=total_gaps,
            gaps_attempted=len(requests),
            error=f"Unexpected search error: {exc}",
        )

    # Step 4: Add targeted provenance to candidates
    _add_targeted_provenance(raw_candidates, requests)

    # Step 5: Select candidates
    sel = selector or get_candidate_selector()
    try:
        selected = sel.select(raw_candidates, product_context=product_context)
    except Exception as exc:
        return TargetedDiscoveryResult(
            status=TargetedDiscoveryStatus.FAILED,
            requests=requests,
            discovery_plan=plan,
            candidates=[c.model_dump() for c in raw_candidates],
            total_gaps=total_gaps,
            gaps_attempted=len(requests),
            sources_found=len(raw_candidates),
            error=f"Selection failed: {exc}",
        )

    logger.info(
        "Targeted discovery completed: %d requests, %d candidates, %d selected",
        len(requests),
        len(raw_candidates),
        len(selected),
    )

    return TargetedDiscoveryResult(
        status=TargetedDiscoveryStatus.COMPLETED,
        requests=requests,
        discovery_plan=plan,
        candidates=[c.model_dump() for c in raw_candidates],
        selected_candidates=[c.model_dump() for c in selected],
        total_gaps=total_gaps,
        gaps_attempted=len(requests),
        sources_found=len(raw_candidates),
        sources_selected=len(selected),
    )


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------

def _add_targeted_provenance(
    candidates: List[CandidateSource],
    requests: List[TargetedDiscoveryRequest],
) -> None:
    """Add targeted discovery provenance to candidates.

    Matches candidates to their originating request via the query text
    in metadata, then adds targeted gap metadata.

    Args:
        candidates: CandidateSource objects to annotate.
        requests: The targeted discovery requests.
    """
    # Build query → request mapping
    query_to_request: Dict[str, TargetedDiscoveryRequest] = {
        r.query.query: r for r in requests
    }

    for candidate in candidates:
        query_text = candidate.metadata.get("query")
        if query_text and query_text in query_to_request:
            req = query_to_request[query_text]
            candidate.metadata["targeted_gap_attribute"] = req.gap.attribute_name
            candidate.metadata["targeted_gap_type"] = req.gap.gap_type.value
            candidate.metadata["targeted_gap_severity"] = req.gap.severity.value
            candidate.metadata["targeted_query"] = req.query.query
            candidate.metadata["targeted_query_purpose"] = req.purpose
