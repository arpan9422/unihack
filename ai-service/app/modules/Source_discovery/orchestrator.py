"""Source Discovery orchestrator.

Thin orchestration layer connecting DiscoveryPlanner to SearchExecutor
and CandidateSelector.

Architecture::

    ProductContext
        ↓
    SourceDiscoveryOrchestrator.discover()
        ↓
    DiscoveryPlanner.plan()
        ↓
    DiscoveryPlan
        ↓
    SearchExecutor.execute_plan()
        ↓
    CandidateSource[]
        ↓
    CandidateSelector.select()
        ↓
    Selected CandidateSource[]

This module:
- Accepts ProductContext
- Calls DiscoveryPlanner (LLM-based planning)
- Passes validated DiscoveryPlan to SearchExecutor
- Passes candidates to CandidateSelector
- Returns selected CandidateSource[]

This module does NOT:
- Contain search logic (SearchExecutor owns that)
- Contain LLM logic (DiscoveryPlanner owns that)
- Contain selection logic (CandidateSelector owns that)
- Call the web acquisition service directly
- Call Ollama directly
- Access Supabase
- Implement autonomous loops
"""
from __future__ import annotations

import logging
from typing import List, Optional

from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.modules.source_discovery.planner import (
    DiscoveryPlanner,
    DiscoveryPlannerError,
    get_discovery_planner,
)
from app.modules.source_discovery.search_executor import (
    SearchExecutionError,
    SearchExecutor,
    get_search_executor,
)
from app.modules.source_discovery.selector import (
    CandidateSelector,
    get_candidate_selector,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class SourceDiscoveryError(Exception):
    """Base exception for source discovery orchestration errors."""


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class SourceDiscoveryOrchestrator:
    """Orchestrates the source discovery pipeline.

    Use ``get_source_discovery_orchestrator()`` to get the singleton instance.

    The orchestrator depends ONLY on:
    - DiscoveryPlanner (generates DiscoveryPlan)
    - SearchExecutor (executes DiscoveryPlan)
    - CandidateSelector (selects final sources)

    It does NOT depend on:
    - Ollama SDK
    - Web acquisition SDKs (SearXNG/Crawl4AI clients)
    - Redis
    - Supabase
    - Langfuse SDK
    """

    def __init__(
        self,
        planner: Optional[DiscoveryPlanner] = None,
        search_executor: Optional[SearchExecutor] = None,
        selector: Optional[CandidateSelector] = None,
        max_selected: int = 20,
    ) -> None:
        """Initialize the orchestrator.

        Args:
            planner: Optional DiscoveryPlanner instance (for testing).
            search_executor: Optional SearchExecutor instance (for testing).
            selector: Optional CandidateSelector instance (for testing).
            max_selected: Maximum number of sources to select.
        """
        self._planner = planner
        self._search_executor = search_executor
        self._selector = selector
        self._max_selected = max_selected

    async def discover(
        self,
        product_context: ProductContext,
        *,
        product_id: Optional[str] = None,
        project_id: Optional[str] = None,
        job_id: Optional[str] = None,
        max_selected: Optional[int] = None,
    ) -> List[CandidateSource]:
        """Run the source discovery pipeline.

        The flow is:
        1. Call DiscoveryPlanner to generate a DiscoveryPlan
        2. Pass the plan to SearchExecutor
        3. Pass candidates to CandidateSelector
        4. Return the selected CandidateSource list

        Args:
            product_context: Product information for discovery.
            product_id: Optional product ID for metadata.
            project_id: Optional project ID for metadata.
            job_id: Optional job ID for metadata.
            max_selected: Optional override for maximum sources to select.
                If None, uses the instance default (self._max_selected).

        Returns:
            List of selected CandidateSource objects.

        Raises:
            SourceDiscoveryError: Orchestration-level error.
            DiscoveryPlannerError: Planning failed (preserved).
            SearchExecutionError: Search execution failed (preserved).
        """
        # Step 1: Get planner
        planner = self._planner
        if planner is None:
            planner = get_discovery_planner()

        # Step 2: Get search executor
        search_executor = self._search_executor
        if search_executor is None:
            search_executor = get_search_executor()

        # Step 3: Get selector
        selector = self._selector
        if selector is None:
            selector = get_candidate_selector()

        # Step 4: Generate DiscoveryPlan
        try:
            plan = await planner.plan(
                product_context,
                product_id=product_id,
                project_id=project_id,
                job_id=job_id,
            )
        except DiscoveryPlannerError:
            # Preserve planner errors as-is
            raise
        except Exception as exc:
            raise SourceDiscoveryError(
                f"Unexpected error during planning: {exc}"
            ) from exc

        # Step 5: Execute plan
        try:
            candidates = await search_executor.execute_plan(
                plan,
                product_context=product_context,
            )
        except SearchExecutionError:
            # Preserve search execution errors as-is
            raise
        except Exception as exc:
            raise SourceDiscoveryError(
                f"Unexpected error during search execution: {exc}"
            ) from exc

        # Step 6: Select candidates
        try:
            limit = max_selected if max_selected is not None else self._max_selected
            selected = selector.select(
                candidates,
                product_context=product_context,
                max_selected=limit,
            )
        except Exception as exc:
            raise SourceDiscoveryError(
                f"Unexpected error during candidate selection: {exc}"
            ) from exc

        logger.info(
            "Source discovery completed: %d candidates found, %d selected",
            len(candidates),
            len(selected),
        )

        return selected


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_orchestrator: Optional[SourceDiscoveryOrchestrator] = None


def get_source_discovery_orchestrator() -> SourceDiscoveryOrchestrator:
    """Return the singleton SourceDiscoveryOrchestrator instance."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = SourceDiscoveryOrchestrator()
    return _orchestrator
