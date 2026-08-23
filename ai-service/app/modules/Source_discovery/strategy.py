"""Source Discovery search strategy contract.

Defines the data structures that a future LLM planning node will
produce to guide the search/fetch execution stage.

Architecture::

    ProductContext
        ↓
    LLM planning (NOT implemented yet)
        ↓
    DiscoveryPlan
        ↓
    search/fetch execution (NOT implemented yet)
        ↓
    CandidateSource[]

IMPORTANT:

This module contains ONLY data contracts and validation.
There are NO LLM calls, NO network requests, NO search execution.
"""
from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.modules.source_discovery.models import SourceType


# ---------------------------------------------------------------------------
# Query priority
# ---------------------------------------------------------------------------

class QueryPriority(int, Enum):
    """Priority of a discovery query.

    Lower values indicate higher priority. Queries should be
    executed in priority order.
    """

    CRITICAL = 1
    HIGH = 2
    MEDIUM = 3
    LOW = 4


# ---------------------------------------------------------------------------
# Discovery query
# ---------------------------------------------------------------------------

class DiscoveryQuery(BaseModel):
    """A single search query/instruction for source discovery.

    This represents WHAT the future execution stage should search for.
    It is NOT a URL or a search result.

    Fields:
        query: The search query text (e.g., "iPhone 15 Pro review").
        source_type: Preferred source type for this query.
        purpose: Why this query is needed (for LLM reasoning).
        priority: Query execution priority.
    """

    query: str = Field(
        ...,
        description="Search query text (not a URL)",
    )
    source_type: SourceType = Field(
        SourceType.OTHER,
        description="Preferred source type for this query",
    )
    purpose: Optional[str] = Field(
        None,
        description="Why this query is needed (for reasoning trace)",
    )
    priority: QueryPriority = Field(
        QueryPriority.MEDIUM,
        description="Query execution priority (lower = higher priority)",
    )


# ---------------------------------------------------------------------------
# Discovery plan
# ---------------------------------------------------------------------------

class DiscoveryPlan(BaseModel):
    """Structured search plan produced by the LLM planning stage.

    This is the primary contract between the LLM planning node
    and the search/fetch execution stage.

    Fields:
        queries: Ordered list of search queries to execute.
        max_sources: Maximum number of sources to collect.
        source_types: Allowed source types for this plan.
        rationale: High-level goal of the discovery plan.
    """

    queries: List[DiscoveryQuery] = Field(
        ...,
        min_length=1,
        max_length=1,
        description="A list containing EXACTLY ONE single search query",
    )
    max_sources: int = Field(
        ...,
        description="Maximum sources to collect",
    )
    source_types: List[SourceType] = Field(
        ...,
        description="Allowed source types for this plan",
    )
    rationale: Optional[str] = Field(
        None,
        description="High-level goal of the discovery plan",
    )


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

class DiscoveryPlanValidationError(Exception):
    """Raised when a DiscoveryPlan fails validation."""

    def __init__(self, errors: List[str]) -> None:
        self.errors = errors
        super().__init__(f"Discovery plan validation failed: {'; '.join(errors)}")


def validate_discovery_plan(plan: DiscoveryPlan) -> None:
    """Validate a DiscoveryPlan for structural correctness.

    This validates ONLY structure and constraints, NOT semantic relevance.

    Rules:
        1. queries must not be empty
        2. Each query must have non-empty query text
        3. Each query priority must be valid
        4. max_sources must be positive and <= 100
        5. source_types must not be empty
        6. All source_types must be valid SourceType values
        7. query text must be at least 1 character after stripping
        8. query text must not exceed 500 characters
        9. purpose must not exceed 200 characters
        10. rationale must not exceed 1000 characters

    Args:
        plan: The DiscoveryPlan to validate.

    Raises:
        DiscoveryPlanValidationError: If validation fails.
    """
    errors: List[str] = []

    # Rule 1: queries must have exactly 1 item
    if not plan.queries or len(plan.queries) != 1:
        errors.append("queries must contain exactly one search query")

    # Rules 2-3, 7-9: validate each query
    for i, query in enumerate(plan.queries):
        if not query.query or not query.query.strip():
            errors.append(f"queries[{i}].query must not be empty")
        elif len(query.query) > 500:
            errors.append(f"queries[{i}].query must not exceed 500 characters")
        if query.priority not in QueryPriority:
            errors.append(f"queries[{i}].priority is not a valid QueryPriority")
        if query.purpose and len(query.purpose) > 200:
            errors.append(f"queries[{i}].purpose must not exceed 200 characters")

    # Rule 4: max_sources must be positive and <= 100
    if plan.max_sources < 1:
        errors.append("max_sources must be at least 1")
    elif plan.max_sources > 100:
        errors.append("max_sources must not exceed 100")

    # Rule 5: source_types must not be empty
    if not plan.source_types:
        errors.append("source_types must not be empty")

    # Rule 6: all source_types must be valid
    for i, st in enumerate(plan.source_types):
        if not isinstance(st, SourceType):
            errors.append(f"source_types[{i}] is not a valid SourceType")

    # Rule 10: rationale length
    if plan.rationale and len(plan.rationale) > 1000:
        errors.append("rationale must not exceed 1000 characters")

    if errors:
        raise DiscoveryPlanValidationError(errors)
