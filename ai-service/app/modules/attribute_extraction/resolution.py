"""Attribute Conflict Resolution contracts.

Defines data models for representing the outcome of resolving an
AttributeConflict. This module does NOT implement any resolution
strategy — it provides ONLY the contract types.

Resolution strategies (SOURCE_PRIORITY, CONFIDENCE, MAJORITY, LLM,
MANUAL) are declared as enum values for future implementation.

This module does NOT:
- Resolve conflicts
- Select winners
- Convert units
- Perform semantic equivalence
- Call LLM or any external service
- Modify AttributeConflict objects
"""
from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictValue,
)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ResolutionStatus(str, Enum):
    """Status of a conflict resolution attempt."""

    PENDING = "pending"
    RESOLVED = "resolved"
    UNRESOLVED = "unresolved"
    FAILED = "failed"


class ResolutionMethod(str, Enum):
    """Method used to resolve a conflict.

    These are declared for future implementation. Do NOT assume
    any strategy logic exists.
    """

    NONE = "none"
    SOURCE_PRIORITY = "source_priority"
    CONFIDENCE = "confidence"
    MAJORITY = "majority"
    LLM = "llm"
    MANUAL = "manual"


# ---------------------------------------------------------------------------
# Resolved Attribute
# ---------------------------------------------------------------------------

class ResolvedAttribute(BaseModel):
    """The result of resolving a single conflict.

    Represents the chosen value after resolution, preserving the
    original evidence source and provenance. The original
    AttributeConflict is never modified.
    """

    attribute_name: str = Field(
        ...,
        description="Normalized attribute name",
    )
    value: str = Field(
        ...,
        description="Resolved value",
    )
    normalized_value: Optional[str] = Field(
        None,
        description="Normalized resolved value if available",
    )
    unit: Optional[str] = Field(
        None,
        description="Unit of measurement if known",
    )
    status: str = Field(
        "resolved",
        description="Extraction status of the resolved attribute",
    )
    resolution_status: ResolutionStatus = Field(
        ...,
        description="Resolution status",
    )
    resolution_method: ResolutionMethod = Field(
        ...,
        description="Resolution method used",
    )
    confidence: float = Field(
        ...,
        description="Confidence score from the chosen source",
        ge=0.0,
        le=1.0,
    )
    evidence_source_url: str = Field(
        ...,
        description="URL of the evidence source for the resolved value",
    )
    supporting_text: Optional[str] = Field(
        None,
        description="Supporting text from evidence",
    )
    resolution_reason: Optional[str] = Field(
        None,
        description="Human-readable explanation of resolution choice",
    )
    competing_values: List[ConflictValue] = Field(
        default_factory=list,
        description="All values that were in conflict",
    )
    metadata: dict = Field(
        default_factory=dict,
        description="Additional resolution metadata",
    )

    @field_validator("attribute_name")
    @classmethod
    def _attribute_name_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("attribute_name must be non-empty")
        return v

    @field_validator("evidence_source_url")
    @classmethod
    def _evidence_source_url_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("evidence_source_url must be non-empty")
        return v


# ---------------------------------------------------------------------------
# Resolution Result
# ---------------------------------------------------------------------------

class ResolutionResult(BaseModel):
    """Outcome of resolving one conflict.

    Contains the resolved attribute (if resolved), the original
    AttributeConflict (unchanged), and metadata about the resolution.
    """

    attribute_name: str = Field(
        ...,
        description="Normalized attribute name for this conflict",
    )
    status: ResolutionStatus = Field(
        ...,
        description="Resolution status",
    )
    resolved_attribute: Optional[ResolvedAttribute] = Field(
        None,
        description="Resolved attribute if status is RESOLVED, else None",
    )
    conflict: AttributeConflict = Field(
        ...,
        description="Original AttributeConflict, unchanged",
    )
    reason: Optional[str] = Field(
        None,
        description="Human-readable reason for this outcome",
    )
    metadata: dict = Field(
        default_factory=dict,
        description="Additional result metadata",
    )

    @field_validator("attribute_name")
    @classmethod
    def _attribute_name_not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("attribute_name must be non-empty")
        return v

    @field_validator("resolved_attribute")
    @classmethod
    def _resolved_must_match_status(
        cls, v: Optional[ResolvedAttribute], info
    ) -> Optional[ResolvedAttribute]:
        status = info.data.get("status")
        if status == ResolutionStatus.RESOLVED and v is None:
            raise ValueError(
                "resolved_attribute is required when status is RESOLVED"
            )
        if status != ResolutionStatus.RESOLVED and v is not None:
            raise ValueError(
                "resolved_attribute must be None when status is not RESOLVED"
            )
        return v
