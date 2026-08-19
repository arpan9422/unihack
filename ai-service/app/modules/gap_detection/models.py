"""Gap Detection data models and contracts.

Defines the expected-attribute taxonomy, gap representation, and
detection result contract for product attribute gap analysis.

All models are Pydantic v2 models for:
- JSON serialization
- Validation
- Checkpoint safety

Do NOT put SDK objects, clients, or runtime state into these models.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Expected attribute taxonomy
# ---------------------------------------------------------------------------

class ExpectedAttribute(BaseModel):
    """An attribute that the product intelligence system expects to find.

    Defines what the system looks for when evaluating extraction
    completeness. The taxonomy is inspectable, deterministic, and
    easy to extend.

    Ordering: expected attributes are evaluated in their declared
    list order (insertion order).
    """

    name: str = Field(
        ...,
        description="Attribute name (e.g. 'brand', 'mpn', 'weight')",
    )
    required: bool = Field(
        ...,
        description="Whether this attribute is required for a complete product",
    )
    description: Optional[str] = Field(
        None,
        description="Human-readable description of this attribute",
    )
    category: Optional[str] = Field(
        None,
        description="Grouping category (e.g. 'core', 'physical', 'commercial')",
    )
    priority: Optional[str] = Field(
        None,
        description="Priority classification ('required', 'important', 'optional')",
    )


# ---------------------------------------------------------------------------
# Gap type
# ---------------------------------------------------------------------------

class GapType(str, Enum):
    """Type of detected gap for a single attribute."""

    MISSING = "missing"
    UNCERTAIN = "uncertain"
    INVALID = "invalid"
    CONFLICT = "conflict"


# ---------------------------------------------------------------------------
# Gap severity
# ---------------------------------------------------------------------------

class GapSeverity(str, Enum):
    """Severity of a detected gap, derived from attribute requirement."""

    REQUIRED = "required"
    IMPORTANT = "important"
    OPTIONAL = "optional"


# ---------------------------------------------------------------------------
# Gap
# ---------------------------------------------------------------------------

class Gap(BaseModel):
    """A single detected attribute gap.

    Contains enough information for later targeted discovery. Preserves
    provenance from the extracted attribute and validation/conflict
    results. The original objects are never modified.
    """

    attribute_name: str = Field(
        ...,
        description="Name of the attribute with a gap",
    )
    gap_type: GapType = Field(
        ...,
        description="Type of gap detected",
    )
    severity: GapSeverity = Field(
        ...,
        description="Severity derived from attribute requirement",
    )
    reason: str = Field(
        ...,
        description="Human-readable explanation of why this gap exists",
    )
    current_value: Optional[str] = Field(
        None,
        description="Current value if attribute partially exists",
    )
    evidence_source_url: Optional[str] = Field(
        None,
        description="URL of the best evidence source if available",
    )
    source_type: Optional[str] = Field(
        None,
        description="Source type classification if available",
    )
    search_provenance: Optional[Dict[str, Any]] = Field(
        None,
        description="Search provenance from the attribute if available",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional gap metadata",
    )


# ---------------------------------------------------------------------------
# Detection status
# ---------------------------------------------------------------------------

class GapDetectionStatus(str, Enum):
    """Overall status of gap detection."""

    COMPLETED = "completed"
    NO_GAPS = "no_gaps"
    HAS_GAPS = "has_gaps"


# ---------------------------------------------------------------------------
# Detection result
# ---------------------------------------------------------------------------

class GapDetectionResult(BaseModel):
    """Result of attribute gap detection.

    Contains detected gaps and aggregate counts. Deterministic and
    JSON-serializable.
    """

    gaps: List[Gap] = Field(
        default_factory=list,
        description="Detected gaps in declaration order",
    )
    total_expected: int = Field(
        0,
        ge=0,
        description="Total expected attributes evaluated",
    )
    present_count: int = Field(
        0,
        ge=0,
        description="Attributes with valid, usable values",
    )
    missing_count: int = Field(
        0,
        ge=0,
        description="Attributes with no usable value",
    )
    uncertain_count: int = Field(
        0,
        ge=0,
        description="Attributes with uncertain extraction",
    )
    invalid_count: int = Field(
        0,
        ge=0,
        description="Attributes that failed validation",
    )
    conflict_count: int = Field(
        0,
        ge=0,
        description="Attributes with unresolved conflicts",
    )
    status: GapDetectionStatus = Field(
        GapDetectionStatus.COMPLETED,
        description="Overall detection status",
    )
