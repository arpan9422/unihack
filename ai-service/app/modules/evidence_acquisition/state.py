"""Evidence Acquisition LangGraph state definition.

This module defines the state that flows through the Evidence Acquisition
pipeline stage. It is designed for LangGraph checkpoint compatibility:

- All fields are JSON-serializable
- No SDK objects, clients, or runtime state
- Uses Pydantic models for validation
- Compatible with Redis checkpointing

The state is intentionally minimal — it carries only the data
needed for the Evidence Acquisition stage to execute.
"""
from __future__ import annotations

from typing import Annotated, List, Optional

from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)


def _merge_evidence(left: list, right: list) -> list:
    """Reducer that appends new evidence items to the evidence list."""
    return left + right


class EvidenceAcquisitionState(TypedDict):
    """State for the Evidence Acquisition pipeline stage.

    This state is checkpoint-safe and contains only serializable data.
    It carries pipeline context, selected sources, and acquired evidence.

    Fields:
        thread_id: LangGraph thread identifier (for checkpoint correlation).
        job_id: Application job identifier.
        project_id: Project identifier.
        product_id: Product identifier.
        selected_sources: Sources selected by Source Discovery.
        evidence_items: Acquired evidence items.
        status: Current acquisition status.
        error: Error message if acquisition failed.
        total_sources: Total sources attempted.
        successful_sources: Sources successfully acquired.
        failed_sources: Sources that failed acquisition.
    """

    thread_id: str
    job_id: Optional[str]
    project_id: Optional[str]
    product_id: Optional[str]
    selected_sources: list  # Serialized SelectedSource list
    evidence_items: Annotated[list[dict], _merge_evidence]  # Serialized EvidenceItem list
    status: str  # EvidenceAcquisitionStatus value
    error: Optional[str]
    total_sources: int
    successful_sources: int
    failed_sources: int


def create_initial_state(
    thread_id: str,
    job_id: Optional[str] = None,
    project_id: Optional[str] = None,
    product_id: Optional[str] = None,
    selected_sources: Optional[List[SelectedSource]] = None,
) -> EvidenceAcquisitionState:
    """Create an initial EvidenceAcquisitionState for a new acquisition run.

    Args:
        thread_id: LangGraph thread identifier.
        job_id: Application job identifier.
        project_id: Project identifier.
        product_id: Product identifier.
        selected_sources: Sources selected by Source Discovery.

    Returns:
        Initialized state with status=PENDING and empty evidence.
    """
    sources_dicts = (
        [s.model_dump() for s in selected_sources]
        if selected_sources
        else []
    )

    return EvidenceAcquisitionState(
        thread_id=thread_id,
        job_id=job_id,
        project_id=project_id,
        product_id=product_id,
        selected_sources=sources_dicts,
        evidence_items=[],
        status=EvidenceAcquisitionStatus.PENDING.value,
        error=None,
        total_sources=len(sources_dicts),
        successful_sources=0,
        failed_sources=0,
    )


def state_to_result(state: EvidenceAcquisitionState) -> EvidenceAcquisitionResult:
    """Convert an EvidenceAcquisitionState to an EvidenceAcquisitionResult.

    This is useful for extracting the final result from the state
    after the Evidence Acquisition stage completes.
    """
    items = [EvidenceItem(**e) for e in state.get("evidence_items", [])]
    return EvidenceAcquisitionResult(
        status=EvidenceAcquisitionStatus(state["status"]),
        evidence_items=items,
        error=state.get("error"),
        total_sources=state.get("total_sources", 0),
        successful_sources=state.get("successful_sources", 0),
        failed_sources=state.get("failed_sources", 0),
    )
