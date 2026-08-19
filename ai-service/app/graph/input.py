"""Input preparation for the Product Intelligence LangGraph.

Converts a ``ProductContext`` plus optional identifiers into a
checkpoint-safe ``GraphState`` dict that can be passed directly to
the compiled graph.

This module is a clean boundary between external input and internal
graph state. It does NOT:

- call any LLM
- call the web acquisition service directly
- call Supabase
- execute the graph
- import LangGraph at module level
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.modules.source_discovery.models import ProductContext
from app.modules.source_discovery.normalizer import normalize_product_context


def create_product_graph_state(
    product_context: ProductContext,
    *,
    thread_id: str,
    job_id: Optional[str] = None,
    project_id: Optional[str] = None,
    product_id: Optional[str] = None,
    environment: Optional[str] = None,
    tags: Optional[list[str]] = None,
    product_intelligence_model: Optional[str] = None,
    product_intelligence_max_selected: Optional[int] = None,
    product_intelligence_feedback_model: Optional[str] = None,
    product_intelligence_feedback_max_selected: Optional[int] = None,
    product_intelligence_feedback_max_rounds: Optional[int] = None,
) -> Dict[str, Any]:
    """Create a checkpoint-safe GraphState from a ProductContext.

    Normalizes the product context using the existing source-discovery
    normalizer, then builds a complete state dict with all fields
    initialized to their correct empty values.

    Args:
        product_context: Product information to analyze.
        thread_id: LangGraph checkpoint thread identifier (required).
        job_id: Optional application job identifier.
        project_id: Optional project identifier.
        product_id: Optional product identifier.
        environment: Optional deployment environment.
        tags: Optional searchable tags for Langfuse trace filtering.
        product_intelligence_model: Optional LLM model override.
        product_intelligence_max_selected: Optional source limit override.
        product_intelligence_feedback_model: Optional LLM model override for feedback.
        product_intelligence_feedback_max_selected: Optional source limit for feedback.
        product_intelligence_feedback_max_rounds: Optional max rounds for feedback.

    Returns:
        A plain dict conforming to the GraphState TypedDict, safe for
        JSON serialization and LangGraph checkpointing.

    Raises:
        ValueError: If product_context.product_name is invalid.
    """
    # Normalize using the existing source-discovery normalizer
    normalized = normalize_product_context(
        product_name=product_context.product_name,
        brand=product_context.brand,
        manufacturer=product_context.manufacturer,
        model_number=product_context.model_number,
        category=product_context.category,
        description=product_context.description,
        sku=product_context.sku,
        upc=product_context.upc,
        extra=product_context.extra if product_context.extra else None,
    )

    # Serialize ProductContext to a plain dict for checkpoint safety
    product_context_dict: Dict[str, Any] = normalized.model_dump()

    return {
        # Thread / checkpoint
        "thread_id": thread_id,
        # Execution state
        "stage": "pending",
        "message": "not started",
        "counter": 0,
        "history": [],
        # Identifiers
        "job_id": job_id,
        "project_id": project_id,
        "product_id": product_id,
        "environment": environment,
        "tags": tags,
        # Evidence Acquisition (empty)
        "selected_sources": None,
        "evidence_items": None,
        "evidence_status": None,
        "evidence_error": None,
        "total_sources": None,
        "successful_sources": None,
        "failed_sources": None,
        # Product Intelligence
        "product_context": product_context_dict,
        "product_intelligence_result": None,
        "product_intelligence_status": None,
        "product_intelligence_error": None,
        "product_intelligence_model": product_intelligence_model,
        "product_intelligence_max_selected": product_intelligence_max_selected,
        # Product Intelligence Feedback (Step 9K)
        "product_intelligence_feedback_result": None,
        "product_intelligence_feedback_status": None,
        "product_intelligence_feedback_error": None,
        "product_intelligence_feedback_model": product_intelligence_feedback_model,
        "product_intelligence_feedback_max_selected": product_intelligence_feedback_max_selected,
        "product_intelligence_feedback_max_rounds": product_intelligence_feedback_max_rounds,
        # Evidence Intelligence (Step 10H/10I)
        "evidence_intelligence_result": None,
        "evidence_intelligence_status": None,
        "evidence_intelligence_error": None,
        # Stage timing instrumentation
        "stage_timings_ms": None,
        # Decomposed stage state fields (initialized empty)
        "category_profile": None,
        "expected_attributes": None,
        "extracted_attributes": None,
        "validation_results": None,
        "conflicts": None,
        "gaps": None,
        "current_round": None,
        "processed_evidence_count": None,
    }
