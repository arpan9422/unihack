"""Deterministic Source-Priority Conflict Resolution.

Resolves attribute conflicts by selecting the value from the
highest-priority source type. Pure synchronous functions — no
external calls, no LLM, no side effects.

Priority order (highest to lowest):
    OFFICIAL > DOCUMENTATION > REVIEW > NEWS > FORUM > SOCIAL > RETAILER > OTHER

If two or more highest-priority sources disagree on value,
the conflict remains UNRESOLVED.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictValue,
)
from app.modules.attribute_extraction.resolution import (
    ResolvedAttribute,
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
)


# ---------------------------------------------------------------------------
# Source priority policy
# ---------------------------------------------------------------------------

SOURCE_PRIORITY_MAP: Dict[str, int] = {
    "official": 8,
    "documentation": 7,
    "review": 6,
    "news": 5,
    "forum": 4,
    "social": 3,
    "retailer": 2,
    "other": 1,
}

_DEFAULT_PRIORITY = 1  # OTHER


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_source_priority(source_type: Optional[str]) -> int:
    """Return numeric priority for a source type string."""
    if source_type is None:
        return _DEFAULT_PRIORITY
    return SOURCE_PRIORITY_MAP.get(source_type.lower(), _DEFAULT_PRIORITY)


def _extract_source_type(cv: ConflictValue) -> Optional[str]:
    """Extract source type from a ConflictValue's metadata/provenance."""
    # Check explicit source_type field first
    if cv.source_type is not None:
        return cv.source_type
    # Fall back to search_provenance
    if "source_type" in cv.search_provenance:
        return cv.search_provenance["source_type"]
    # Fall back to metadata
    if "source_type" in cv.metadata:
        return cv.metadata["source_type"]
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def resolve_conflict_by_source_priority(
    conflict: AttributeConflict,
) -> ResolutionResult:
    """Resolve a conflict by selecting the highest-priority source.

    If one source type has strictly higher priority than all others,
    the conflict is RESOLVED with that source's value. If two or more
    highest-priority sources have different values, the conflict
    remains UNRESOLVED.

    Args:
        conflict: The AttributeConflict to resolve.

    Returns:
        ResolutionResult with status RESOLVED or UNRESOLVED.
    """
    if not conflict.values or len(conflict.values) < 2:
        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.UNRESOLVED,
            conflict=conflict,
            reason="Insufficient distinct values to resolve",
        )

    # Group values by their usable comparable value
    value_groups: Dict[str, List[ConflictValue]] = {}
    for cv in conflict.values:
        key = cv.normalized_value or cv.value
        if key is None or not key.strip():
            continue
        key = key.strip()
        if key not in value_groups:
            value_groups[key] = []
        value_groups[key].append(cv)

    if len(value_groups) < 2:
        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.UNRESOLVED,
            conflict=conflict,
            reason="No distinct usable values to resolve",
        )

    # Find the highest priority among all values
    max_priority = 0
    for cv in conflict.values:
        st = _extract_source_type(cv)
        p = _get_source_priority(st)
        if p > max_priority:
            max_priority = p

    # Collect all values that have the highest priority
    highest_priority_values: List[ConflictValue] = []
    highest_priority_source_types: set = set()
    for cv in conflict.values:
        st = _extract_source_type(cv)
        p = _get_source_priority(st)
        if p == max_priority:
            highest_priority_values.append(cv)
            highest_priority_source_types.add(st or "other")

    # Check if all highest-priority values agree
    highest_value_keys = {
        (cv.normalized_value or cv.value or "").strip()
        for cv in highest_priority_values
    }

    if len(highest_value_keys) == 1:
        # One clear winner (or all highest-priority sources agree)
        winner = highest_priority_values[0]
        winning_value = winner.normalized_value or winner.value or ""
        winning_st = _extract_source_type(winner) or "other"

        resolved = ResolvedAttribute(
            attribute_name=conflict.attribute_name,
            value=winner.value or "",
            normalized_value=winner.normalized_value,
            unit=None,
            status="resolved",
            resolution_status=ResolutionStatus.RESOLVED,
            resolution_method=ResolutionMethod.SOURCE_PRIORITY,
            confidence=winner.confidence,
            evidence_source_url=winner.evidence_source_url,
            supporting_text=winner.supporting_text,
            resolution_reason=(
                f"Resolved by source priority: {winning_st} source selected "
                f"over lower-priority sources"
            ),
            competing_values=list(conflict.values),
        )

        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.RESOLVED,
            resolved_attribute=resolved,
            conflict=conflict,
            reason=(
                f"Source priority resolution: {winning_st} source has "
                f"highest configured priority ({max_priority})"
            ),
        )

    # Tie: multiple highest-priority sources disagree
    return ResolutionResult(
        attribute_name=conflict.attribute_name,
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
        reason=(
            f"Unresolved: highest-priority sources "
            f"({', '.join(sorted(highest_priority_source_types))}) "
            f"disagree on value"
        ),
    )
