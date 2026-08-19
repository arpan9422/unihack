"""Targeted Discovery data models and contracts.

Defines the request, result, and query generation logic for
gap-driven targeted source discovery. This module does NOT:

- Call the web acquisition service
- Call LLM
- Execute searches
- Access databases
- Modify existing source discovery or gap detection
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.modules.gap_detection.models import Gap, GapSeverity, GapType
from app.modules.source_discovery.models import ProductContext, SourceType
from app.modules.source_discovery.strategy import (
    DiscoveryPlan,
    DiscoveryQuery,
    QueryPriority,
)


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

class TargetedDiscoveryStatus(str, Enum):
    """Status of targeted discovery execution."""

    COMPLETED = "completed"
    NO_GAPS = "no_gaps"
    PARTIAL = "partial"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------

class TargetedDiscoveryRequest(BaseModel):
    """A single targeted discovery request derived from a detected gap.

    Contains the gap, the generated query, and metadata needed for
    provenance tracking.
    """

    gap: Gap = Field(
        ...,
        description="The detected gap driving this request",
    )
    query: DiscoveryQuery = Field(
        ...,
        description="The generated discovery query for this gap",
    )
    purpose: str = Field(
        ...,
        description="Why this query is needed (human-readable)",
    )
    preferred_source_types: List[SourceType] = Field(
        default_factory=list,
        description="Preferred source types for this gap",
    )


# ---------------------------------------------------------------------------
# Source type policy
# ---------------------------------------------------------------------------

# Default source type preferences by gap type.
# Technical gaps prefer official/documentation sources.
# Product characteristic gaps include review sources.
_GAP_SOURCE_TYPE_POLICY: Dict[GapType, List[SourceType]] = {
    GapType.MISSING: [
        SourceType.OFFICIAL,
        SourceType.DOCUMENTATION,
        SourceType.REVIEW,
    ],
    GapType.UNCERTAIN: [
        SourceType.OFFICIAL,
        SourceType.DOCUMENTATION,
    ],
    GapType.INVALID: [
        SourceType.OFFICIAL,
        SourceType.DOCUMENTATION,
    ],
    GapType.CONFLICT: [
        SourceType.OFFICIAL,
        SourceType.DOCUMENTATION,
        SourceType.REVIEW,
        SourceType.NEWS,
    ],
}


def _get_source_types_for_gap(gap: Gap) -> List[SourceType]:
    """Return preferred source types for a gap type."""
    return list(_GAP_SOURCE_TYPE_POLICY.get(gap.gap_type, [
        SourceType.OFFICIAL,
        SourceType.DOCUMENTATION,
    ]))


# ---------------------------------------------------------------------------
# Severity → priority mapping
# ---------------------------------------------------------------------------

_SEVERITY_PRIORITY_MAP: Dict[GapSeverity, QueryPriority] = {
    GapSeverity.REQUIRED: QueryPriority.CRITICAL,
    GapSeverity.IMPORTANT: QueryPriority.HIGH,
    GapSeverity.OPTIONAL: QueryPriority.MEDIUM,
}


def _priority_from_severity(severity: GapSeverity) -> QueryPriority:
    """Map gap severity to query priority."""
    return _SEVERITY_PRIORITY_MAP.get(severity, QueryPriority.MEDIUM)


# ---------------------------------------------------------------------------
# Query generation
# ---------------------------------------------------------------------------

def build_targeted_query(
    product_context: ProductContext,
    gap: Gap,
) -> str:
    """Build a deterministic, gap-specific search query.

    The query is constructed from ProductContext fields and the gap
    attribute name. Different attributes produce different queries.

    The query is NOT an instruction to an LLM — it is a search engine
    query string. Product descriptions are included only when they
    add search specificity.

    Args:
        product_context: Product information.
        gap: The detected gap to target.

    Returns:
        A deterministic search query string.
    """
    parts: List[str] = []

    # Add brand if available (helps narrow search)
    if product_context.brand:
        parts.append(product_context.brand.strip())

    # Add product name (always required)
    if product_context.product_name:
        parts.append(product_context.product_name.strip())

    # Add model number if available (helps narrow search)
    if product_context.model_number:
        parts.append(product_context.model_number.strip())

    # Add the specific attribute name (gap-specific)
    attr_name = gap.attribute_name.replace("_", " ").strip()
    parts.append(attr_name)

    # Add "specifications" for technical attributes
    parts.append("specifications")

    return " ".join(parts)


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------

class TargetedDiscoveryResult(BaseModel):
    """Result of targeted discovery for detected gaps.

    Contains the generated requests, execution plan, and discovered
    candidates. All fields are JSON-serializable.
    """

    status: TargetedDiscoveryStatus = Field(
        TargetedDiscoveryStatus.COMPLETED,
        description="Overall discovery status",
    )
    requests: List[TargetedDiscoveryRequest] = Field(
        default_factory=list,
        description="Generated targeted discovery requests",
    )
    discovery_plan: Optional[DiscoveryPlan] = Field(
        None,
        description="The generated DiscoveryPlan (if requests existed)",
    )
    candidates: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Raw candidates from SearchExecutor (serialized)",
    )
    selected_candidates: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Selected candidates from CandidateSelector (serialized)",
    )
    total_gaps: int = Field(
        0,
        ge=0,
        description="Total gaps provided",
    )
    gaps_attempted: int = Field(
        0,
        ge=0,
        description="Gaps that generated queries",
    )
    sources_found: int = Field(
        0,
        ge=0,
        description="Total sources discovered",
    )
    sources_selected: int = Field(
        0,
        ge=0,
        description="Sources selected after filtering",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if discovery failed",
    )
