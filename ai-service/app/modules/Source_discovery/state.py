"""Source Discovery LangGraph state definition.

This module defines the state that flows through the Source Discovery
pipeline stage. It is designed for LangGraph checkpoint compatibility:

- All fields are JSON-serializable
- No SDK objects, clients, or runtime state
- Uses Pydantic models for validation
- Compatible with Redis checkpointing

The state is intentionally minimal — it carries only the data
needed for the Source Discovery stage to execute.
"""
from __future__ import annotations

from typing import Annotated, List, Optional

from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from app.modules.source_discovery.models import (
    CandidateSource,
    ProductContext,
    SourceDiscoveryResult,
    SourceDiscoveryStatus,
)


def _merge_sources(left: list, right: list) -> list:
    """Reducer that appends new sources to the sources list."""
    return left + right


class SourceDiscoveryState(TypedDict):
    """State for the Source Discovery pipeline stage.

    This state is checkpoint-safe and contains only serializable data.
    It carries pipeline context, product information, and discovery results.

    Fields:
        thread_id: LangGraph thread identifier (for checkpoint correlation).
        job_id: Application job identifier.
        project_id: Project identifier.
        product_id: Product identifier.
        product_context: Product information needed for source discovery.
        status: Current discovery status.
        sources: List of discovered candidate sources.
        error: Error message if discovery failed.
        total_found: Total sources found.
        total_relevant: Sources passing relevance threshold.
    """

    thread_id: str
    job_id: Optional[str]
    project_id: Optional[str]
    product_id: Optional[str]
    product_context: dict  # Serialized ProductContext
    status: str  # SourceDiscoveryStatus value
    sources: Annotated[list[dict], _merge_sources]  # Serialized CandidateSource list
    error: Optional[str]
    total_found: int
    total_relevant: int


def create_initial_state(
    thread_id: str,
    job_id: Optional[str] = None,
    project_id: Optional[str] = None,
    product_id: Optional[str] = None,
    product_context: Optional[ProductContext] = None,
) -> SourceDiscoveryState:
    """Create an initial SourceDiscoveryState for a new discovery run.

    Args:
        thread_id: LangGraph thread identifier.
        job_id: Application job identifier.
        project_id: Project identifier.
        product_id: Product identifier.
        product_context: Product information for discovery.

    Returns:
        Initialized state with status=PENDING and empty sources.
    """
    ctx_dict = product_context.model_dump() if product_context else {}

    return SourceDiscoveryState(
        thread_id=thread_id,
        job_id=job_id,
        project_id=project_id,
        product_id=product_id,
        product_context=ctx_dict,
        status=SourceDiscoveryStatus.PENDING.value,
        sources=[],
        error=None,
        total_found=0,
        total_relevant=0,
    )


def state_to_result(state: SourceDiscoveryState) -> SourceDiscoveryResult:
    """Convert a SourceDiscoveryState to a SourceDiscoveryResult.

    This is useful for extracting the final result from the state
    after the Source Discovery stage completes.
    """
    sources = [CandidateSource(**s) for s in state.get("sources", [])]
    return SourceDiscoveryResult(
        status=SourceDiscoveryStatus(state["status"]),
        sources=sources,
        error=state.get("error"),
        total_found=state.get("total_found", 0),
        total_relevant=state.get("total_relevant", 0),
    )
