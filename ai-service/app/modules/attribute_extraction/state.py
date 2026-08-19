"""Attribute Extraction LangGraph state definition.

This module defines the state that flows through the Attribute Extraction
pipeline stage. It is designed for LangGraph checkpoint compatibility:

- All fields are JSON-serializable
- No SDK objects, clients, or runtime state
- Compatible with Redis checkpointing
"""
from __future__ import annotations

from typing import Annotated, List, Optional

from typing_extensions import TypedDict

from app.modules.attribute_extraction.models import (
    AttributeExtractionResult,
    AttributeExtractionStatus,
    ExtractedAttribute,
    ExtractionStatus,
)


def _merge_attributes(left: list, right: list) -> list:
    """Reducer that appends new attributes to the attribute list."""
    return (left or []) + (right or [])


class AttributeExtractionState(TypedDict):
    """State for the Attribute Extraction pipeline stage.

    This state is checkpoint-safe and contains only serializable data.

    Fields:
        thread_id: LangGraph thread identifier.
        job_id: Application job identifier.
        project_id: Project identifier.
        product_id: Product identifier.
        evidence_items: Serialized EvidenceItem list (input).
        attributes: Serialized ExtractedAttribute list (output).
        status: Current extraction status.
        error: Error message if extraction failed.
        total_attributes: Total attributes attempted.
        extracted_count: Attributes successfully extracted.
        uncertain_count: Attributes with uncertain extraction.
        failed_count: Attributes that failed extraction.
    """

    thread_id: str
    job_id: Optional[str]
    project_id: Optional[str]
    product_id: Optional[str]
    evidence_items: list  # Serialized EvidenceItem list
    attributes: Annotated[list[dict], _merge_attributes]  # Serialized ExtractedAttribute list
    status: str  # AttributeExtractionStatus value
    error: Optional[str]
    total_attributes: int
    extracted_count: int
    uncertain_count: int
    failed_count: int


def create_initial_state(
    thread_id: str,
    job_id: Optional[str] = None,
    project_id: Optional[str] = None,
    product_id: Optional[str] = None,
    evidence_items: Optional[list] = None,
) -> AttributeExtractionState:
    """Create an initial AttributeExtractionState for a new extraction run.

    Args:
        thread_id: LangGraph thread identifier.
        job_id: Application job identifier.
        project_id: Project identifier.
        product_id: Product identifier.
        evidence_items: Serialized EvidenceItem dicts (input).

    Returns:
        Initialized state with status=PENDING and empty attributes.
    """
    return AttributeExtractionState(
        thread_id=thread_id,
        job_id=job_id,
        project_id=project_id,
        product_id=product_id,
        evidence_items=evidence_items or [],
        attributes=[],
        status=AttributeExtractionStatus.PENDING.value,
        error=None,
        total_attributes=0,
        extracted_count=0,
        uncertain_count=0,
        failed_count=0,
    )


def state_to_result(state: AttributeExtractionState) -> AttributeExtractionResult:
    """Convert an AttributeExtractionState to an AttributeExtractionResult."""
    attrs = [ExtractedAttribute(**a) for a in state.get("attributes", [])]
    return AttributeExtractionResult(
        status=AttributeExtractionStatus(state["status"]),
        attributes=attrs,
        error=state.get("error"),
        total_attributes=state.get("total_attributes", 0),
        extracted_count=state.get("extracted_count", 0),
        uncertain_count=state.get("uncertain_count", 0),
        failed_count=state.get("failed_count", 0),
    )
