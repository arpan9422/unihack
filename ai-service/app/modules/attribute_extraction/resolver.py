"""Deterministic Combined Conflict Resolution.

Applies source-priority resolution first. If source priority produces
a unique winner, returns that result. If source priority has a tie
(multiple highest-priority values disagree), applies confidence-based
resolution among only the highest-priority candidates.

Pure synchronous functions — no external calls, no LLM, no side effects.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)
from app.modules.attribute_extraction.resolution import (
    ResolvedAttribute,
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.source_priority_resolver import (
    SOURCE_PRIORITY_MAP,
    _extract_source_type,
    _get_source_priority,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _usable_confidence(cv: ConflictValue) -> Optional[float]:
    """Return the confidence if usable, else None."""
    c = cv.confidence
    if c is None:
        return None
    if not (0.0 <= c <= 1.0):
        return None
    return c


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def resolve_conflict(
    conflict: AttributeConflict,
) -> ResolutionResult:
    """Resolve a conflict using source priority, then confidence for ties.

    Resolution strategy:
    1. Apply source-priority resolution.
    2. If source priority produces a unique winner → return that result.
    3. If source priority has a tie (highest-priority values disagree) →
       apply confidence-based resolution among ONLY the highest-priority
       candidates.
    4. If confidence also ties → UNRESOLVED.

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

    # --- Step 1: Source priority resolution ---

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
        # Source priority produced a unique winner (or all agree)
        winner = highest_priority_values[0]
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
            metadata=winner.metadata,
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

    # --- Step 2: Source priority tie → confidence among highest-priority ---

    # Filter to only highest-priority values for confidence comparison
    scored: List[tuple] = []
    for cv in highest_priority_values:
        c = _usable_confidence(cv)
        if c is not None:
            scored.append((c, cv))

    if len(scored) < 2:
        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.UNRESOLVED,
            conflict=conflict,
            reason=(
                f"Unresolved: highest-priority sources "
                f"({', '.join(sorted(highest_priority_source_types))}) "
                f"disagree on value with insufficient confidence data"
            ),
        )

    # Find the highest confidence among highest-priority values
    max_confidence = max(c for c, _ in scored)

    # Collect all highest-priority values with the highest confidence
    highest_conf = [(c, cv) for c, cv in scored if c == max_confidence]

    # Check if all highest-confidence values agree
    highest_conf_value_keys = {
        (cv.normalized_value or cv.value or "").strip()
        for _, cv in highest_conf
    }

    if len(highest_conf_value_keys) == 1:
        # Confidence broke the tie
        winner_cv = highest_conf[0][1]
        winning_st = _extract_source_type(winner_cv) or "other"

        resolved = ResolvedAttribute(
            attribute_name=conflict.attribute_name,
            value=winner_cv.value or "",
            normalized_value=winner_cv.normalized_value,
            unit=None,
            status="resolved",
            resolution_status=ResolutionStatus.RESOLVED,
            resolution_method=ResolutionMethod.CONFIDENCE,
            confidence=winner_cv.confidence,
            evidence_source_url=winner_cv.evidence_source_url,
            supporting_text=winner_cv.supporting_text,
            resolution_reason=(
                f"Resolved by confidence among tied highest-priority sources "
                f"({winning_st}): confidence {max_confidence:.4f} uniquely "
                f"selected"
            ),
            competing_values=list(conflict.values),
            metadata=winner_cv.metadata,
        )

        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.RESOLVED,
            resolved_attribute=resolved,
            conflict=conflict,
            reason=(
                f"Confidence resolution among tied {winning_st} sources: "
                f"highest confidence ({max_confidence:.4f}) uniquely selected"
            ),
        )

    # Confidence also tied → unresolved
    return ResolutionResult(
        attribute_name=conflict.attribute_name,
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
        reason=(
            f"Unresolved: highest-priority sources "
            f"({', '.join(sorted(highest_priority_source_types))}) "
            f"have equal confidence ({max_confidence:.4f}) and disagree "
            f"on value"
        ),
    )
