"""Deterministic Confidence-Based Conflict Resolution.

Resolves attribute conflicts by selecting the value with the
highest confidence score. Pure synchronous functions — no
external calls, no LLM, no side effects.

If two or more values share the highest confidence,
the conflict remains UNRESOLVED.
"""
from __future__ import annotations

from typing import List, Optional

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


def _extract_source_type(cv: ConflictValue) -> Optional[str]:
    """Extract source type from a ConflictValue's metadata/provenance."""
    if cv.source_type is not None:
        return cv.source_type
    if "source_type" in cv.search_provenance:
        return cv.search_provenance["source_type"]
    if "source_type" in cv.metadata:
        return cv.metadata["source_type"]
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def resolve_conflict_by_confidence(
    conflict: AttributeConflict,
) -> ResolutionResult:
    """Resolve a conflict by selecting the value with highest confidence.

    If exactly one value has strictly highest confidence, the conflict
    is RESOLVED with that value. If two or more values share the
    highest confidence, the conflict remains UNRESOLVED.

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

    # Collect usable confidence values
    scored: List[tuple] = []
    for cv in conflict.values:
        c = _usable_confidence(cv)
        if c is not None:
            scored.append((c, cv))

    if len(scored) < 2:
        return ResolutionResult(
            attribute_name=conflict.attribute_name,
            status=ResolutionStatus.UNRESOLVED,
            conflict=conflict,
            reason="Insufficient usable confidence values to resolve",
        )

    # Find the highest confidence
    max_confidence = max(c for c, _ in scored)

    # Collect all values with the highest confidence
    highest = [(c, cv) for c, cv in scored if c == max_confidence]

    # Check if all highest-confidence values agree on the value
    highest_value_keys = {
        (cv.normalized_value or cv.value or "").strip()
        for _, cv in highest
    }

    if len(highest_value_keys) == 1:
        # One clear winner (or all highest-confidence sources agree)
        winner_cv = highest[0][1]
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
                f"Resolved by confidence: value with highest confidence "
                f"({max_confidence:.4f}) selected"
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
                f"Confidence resolution: highest confidence "
                f"({max_confidence:.4f}) uniquely selected"
            ),
        )

    # Tie: multiple highest-confidence values disagree
    return ResolutionResult(
        attribute_name=conflict.attribute_name,
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
        reason=(
            f"Unresolved: {len(highest)} values share highest confidence "
            f"({max_confidence:.4f}) but disagree on value"
        ),
    )
