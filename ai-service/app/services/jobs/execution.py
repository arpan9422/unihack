"""AI job execution service.

Orchestrates graph-based product intelligence execution by composing
the existing input preparation, graph construction, and tracing layers.

Public API:

    execute_ai_job(product_context, *, thread_id, ...) -> JobExecutionResult
"""
from __future__ import annotations

import copy
import json
import logging
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.graph.graph import build_graph, invoke_with_tracing
from app.graph.input import create_product_graph_state
from app.modules.source_discovery.models import ProductContext

logger = logging.getLogger(__name__)

# Default persist flag — False for backward compatibility with existing tests.
_DEFAULT_PERSIST = False


def default_persist() -> bool:
    """Return whether result persistence is enabled by default.

    Persistence is enabled when a PostgreSQL ``DATABASE_URL`` is
    configured. Callers that opt into persistence (production routes and
    queue executors) use this so results are persisted automatically once
    the database is configured, without changing execute_ai_job's
    backward-compatible default.

    Returns:
        True if DATABASE_URL is configured, False otherwise.
    """
    try:
        from app.core.config import get_settings
        return bool((get_settings().database_url or "").strip())
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Execution status
# ---------------------------------------------------------------------------

class ExecutionStatus(str, Enum):
    """Outcome of a graph execution attempt."""

    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    INTERRUPTED = "INTERRUPTED"


# ---------------------------------------------------------------------------
# Execution result
# ---------------------------------------------------------------------------

class JobExecutionResult(BaseModel):
    """Result of an AI job execution through the graph pipeline.

    Contains execution-level information only — not the full attribute
    extraction detail, which lives in the product_intelligence_result
    inside final_state.
    """

    status: ExecutionStatus = Field(..., description="Execution outcome")
    thread_id: str = Field(..., description="Graph thread identifier used")
    job_id: Optional[str] = Field(None, description="Application job identifier")
    project_id: Optional[str] = Field(None, description="Project identifier")
    product_id: Optional[str] = Field(None, description="Product identifier")
    final_state: Optional[Dict[str, Any]] = Field(
        None, description="Serialized final GraphState"
    )
    error: Optional[str] = Field(None, description="Error message if failed")
    persisted: bool = Field(
        False, description="Whether results were persisted to PostgreSQL"
    )
    persistence_error: Optional[str] = Field(
        None, description="Error message if persistence failed"
    )


# ---------------------------------------------------------------------------
# Public service API
# ---------------------------------------------------------------------------

async def execute_ai_job(
    product_context: ProductContext,
    *,
    thread_id: str,
    job_id: Optional[str] = None,
    project_id: Optional[str] = None,
    product_id: Optional[str] = None,
    environment: Optional[str] = None,
    tags: Optional[list[str]] = None,
    model: Optional[str] = None,
    max_selected: int = 20,
    include_product_intelligence: bool = True,
    include_product_intelligence_feedback: bool = False,
    feedback_model: Optional[str] = None,
    feedback_max_selected: Optional[int] = None,
    feedback_max_rounds: Optional[int] = None,
    checkpointer=None,
    persist: bool = _DEFAULT_PERSIST,
) -> JobExecutionResult:
    """Execute an AI product intelligence job through the LangGraph pipeline.

    Composes the existing input preparation, graph construction, and
    tracing layers without bypassing any of them.

    Args:
        product_context: Product information to analyze.
        thread_id: LangGraph checkpoint thread identifier.
        job_id: Optional application job identifier.
        project_id: Optional project identifier.
        product_id: Optional product identifier.
        environment: Optional deployment environment.
        tags: Optional searchable tags for Langfuse trace filtering.
        model: Optional LLM model override for PI pipeline.
        max_selected: Maximum sources to select (default 20).
        include_product_intelligence: Whether to include the PI node.
        include_product_intelligence_feedback: Whether to include the
            PI Feedback node. Takes precedence over include_product_intelligence.
        feedback_model: Optional LLM model override for feedback loop.
        feedback_max_selected: Optional source limit for feedback loop.
        feedback_max_rounds: Optional max rounds for feedback loop.
        checkpointer: Optional LangGraph checkpointer. If ``None``,
            an in-memory checkpointer is used (no persistence).
        persist: Whether to persist results to PostgreSQL. Defaults to
            False for backward compatibility with existing tests.

    Returns:
        A ``JobExecutionResult`` with execution status, identifiers,
        and the serialized final GraphState.
    """
    # Step 1: Prepare GraphState from ProductContext
    initial_state = create_product_graph_state(
        product_context,
        thread_id=thread_id,
        job_id=job_id,
        project_id=project_id,
        product_id=product_id,
        environment=environment,
        tags=tags,
        product_intelligence_model=model,
        product_intelligence_max_selected=max_selected,
        product_intelligence_feedback_model=feedback_model,
        product_intelligence_feedback_max_selected=feedback_max_selected,
        product_intelligence_feedback_max_rounds=feedback_max_rounds,
    )

    # Step 2: Build graph with appropriate nodes.
    # The decomposed stage orchestration is the intended production path for
    # product intelligence: category resolution → source discovery → evidence
    # acquisition → attribute extraction → gap detection → conditional targeted
    # feedback (bounded) → process. The include_* kwargs are preserved for
    # backward compatibility (tests assert they are passed through).
    graph = build_graph(
        checkpointer=checkpointer,
        decomposed=include_product_intelligence,
        include_product_intelligence=include_product_intelligence,
        include_product_intelligence_feedback=include_product_intelligence_feedback,
    )

    # Step 3: Execute with tracing
    try:
        final_state = await invoke_with_tracing(
            graph,
            initial_state,
            thread_id,
            job_id=job_id,
            project_id=project_id,
            product_id=product_id,
            environment=environment,
            tags=tags,
            checkpointer=checkpointer,
        )

        final_state = copy.deepcopy(final_state)

        # Determine status from final state
        stage = final_state.get("stage", "")
        pi_status = final_state.get("product_intelligence_status")
        feedback_status = final_state.get("product_intelligence_feedback_status")

        if stage == "interrupted" or final_state.get("interrupted"):
            status = ExecutionStatus.INTERRUPTED
        elif pi_status == "failed" or feedback_status == "failed":
            status = ExecutionStatus.FAILED
        elif stage in (
            "processed",
            "product_intelligence_complete",
            "product_intelligence_feedback_complete",
        ):
            status = ExecutionStatus.COMPLETED
        else:
            status = ExecutionStatus.COMPLETED

        # Determine error from feedback or PI
        error = final_state.get("product_intelligence_feedback_error") or final_state.get(
            "product_intelligence_error"
        )

        # Build canonical ProductIntelligenceReport if PI or feedback result is present and persistence/job is active
        if final_state and (persist or job_id or product_id) and (
            final_state.get("product_intelligence_feedback_result")
            or final_state.get("product_intelligence_result")
        ):
            try:
                from app.modules.product_intelligence.report import (
                    build_product_intelligence_report,
                )
                pi_report = build_product_intelligence_report(
                    final_state,
                    product_context=product_context,
                    product_id=product_id,
                    job_id=job_id,
                    project_id=project_id,
                )
                final_state["product_intelligence_report"] = pi_report.model_dump()
                final_state["canonical_product_intelligence_response"] = (
                    pi_report.to_canonical_dict()
                )
            except Exception as rep_exc:
                logger.warning("Failed to build product intelligence report in execution: %s", rep_exc)

        # Persist results if requested and IDs are available
        persistence_result = None
        if persist and job_id and project_id and product_id:
            try:
                from app.services.jobs.persistence import persist_job_results
                persistence_result = await persist_job_results(
                    product_id=product_id,
                    project_id=project_id,
                    job_id=job_id,
                    product_context=product_context,
                    execution_status=status.value,
                    final_state=final_state,
                    error=error,
                )
                if not persistence_result.ok:
                    logger.error(
                        "Persistence failed for job %s: %s",
                        job_id,
                        persistence_result.error,
                    )
            except Exception as persist_exc:
                logger.exception(
                    "Unexpected persistence error for job %s", job_id
                )
                persistence_result = type("FakeResult", (), {
                    "ok": False,
                    "error": str(persist_exc),
                    "tables_written": [],
                })()

        return JobExecutionResult(
            status=status,
            thread_id=thread_id,
            job_id=job_id,
            project_id=project_id,
            product_id=product_id,
            final_state=final_state,
            error=error,
            persisted=persistence_result.ok if persistence_result else False,
            persistence_error=persistence_result.error if persistence_result and not persistence_result.ok else None,
        )

    except Exception as exc:
        logger.exception("Graph execution failed for thread %s", thread_id)
        return JobExecutionResult(
            status=ExecutionStatus.FAILED,
            thread_id=thread_id,
            job_id=job_id,
            project_id=project_id,
            product_id=product_id,
            final_state=None,
            error=str(exc),
        )
