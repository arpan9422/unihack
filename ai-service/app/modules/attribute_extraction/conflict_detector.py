"""Attribute Conflict Detection deterministic service.

Identifies disagreement across extracted attributes by grouping
on normalized attribute_name and comparing usable values. Pure
functions only — no external calls, no LLM, no side effects.

This module does NOT:
- Resolve conflicts
- Select winners
- Convert units
- Perform semantic equivalence
- Call LLM or any external service
- Deduplicate source records
"""
from __future__ import annotations

import re
from collections import defaultdict
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.modules.attribute_extraction.models import ExtractedAttribute

_MULTISPACE = re.compile(r"[ \t]+")
_WHITESPACE_SEP = re.compile(r"[\s]+")
_TRAILING_UNDERSCORES = re.compile(r"_+")


# ---------------------------------------------------------------------------
# Contracts
# ---------------------------------------------------------------------------

class ConflictType(str, Enum):
    """Type of detected conflict."""

    CONFLICT = "conflict"


class ConflictValue(BaseModel):
    """A single value contributing to a conflict or agreement group.

    Preserves the full provenance of the original attribute.
    """

    value: Optional[str] = Field(
        None,
        description="Original extracted value",
    )
    normalized_value: Optional[str] = Field(
        None,
        description="Normalized value if available",
    )
    evidence_source_url: str = Field(
        ...,
        description="URL of the evidence source",
    )
    product_match_confidence: float = Field(
        1.0,
        description="Confidence that evidence matches product",
    )
    attribute_confidence: float = Field(
        1.0,
        description="Confidence that attribute semantically belongs",
    )
    confidence: float = Field(
        ...,
        description="Confidence score from extraction",
    )
    supporting_text: Optional[str] = Field(
        None,
        description="Supporting text from evidence",
    )
    source_type: Optional[str] = Field(
        None,
        description="Source type classification (e.g. official, review, forum)",
    )
    search_provenance: dict = Field(
        default_factory=dict,
        description="Search provenance from the original attribute",
    )
    metadata: dict = Field(
        default_factory=dict,
        description="Additional metadata from the original attribute",
    )


class AttributeConflict(BaseModel):
    """A detected conflict across multiple attributes with the same name.

    Contains all conflicting values with full provenance. Does NOT
    select a winner or resolve the conflict.
    """

    attribute_name: str = Field(
        ...,
        description="Normalized attribute name for this conflict group",
    )
    values: List[ConflictValue] = Field(
        ...,
        description="All conflicting values with provenance",
    )
    conflict_type: ConflictType = Field(
        ConflictType.CONFLICT,
        description="Type of conflict detected",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize_attribute_name(name: str) -> str:
    """Normalize attribute name for grouping (same as normalizer)."""
    normalized = name.strip()
    normalized = _MULTISPACE.sub(" ", normalized)
    normalized = normalized.lower()
    normalized = _WHITESPACE_SEP.sub("_", normalized)
    normalized = _TRAILING_UNDERSCORES.sub("_", normalized)
    normalized = normalized.strip("_")
    return normalized


def _usable_value(attr: ExtractedAttribute) -> Optional[str]:
    """Return the best comparable value, or None if unusable."""
    candidate = attr.normalized_value or attr.value
    if candidate is not None and candidate.strip():
        return candidate.strip()
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_attribute_conflicts(
    attributes: List[ExtractedAttribute],
) -> List[AttributeConflict]:
    """Detect conflicts across extracted attributes.

    Groups attributes by normalized attribute_name, compares usable
    values, and returns AttributeConflict objects for groups with
    multiple distinct values.

    Args:
        attributes: List of extracted attributes to analyze.

    Returns:
        List of AttributeConflict objects, one per conflicting group.
        Empty list if no conflicts detected. Deterministic ordering:
        alphabetical by attribute_name, then by evidence_source_url.
    """
    if not attributes:
        return []

    # Group by normalized attribute_name
    groups: Dict[str, List[ExtractedAttribute]] = defaultdict(list)
    for attr in attributes:
        key = _normalize_attribute_name(attr.attribute_name)
        groups[key].append(attr)

    conflicts: List[AttributeConflict] = []

    for group_name in sorted(groups.keys()):
        group_attrs = groups[group_name]

        # Build conflict values, skipping unusable values
        conflict_values: List[ConflictValue] = []
        for attr in group_attrs:
            uv = _usable_value(attr)
            if uv is None:
                continue
            conflict_values.append(
                ConflictValue(
                    value=attr.value,
                    normalized_value=attr.normalized_value,
                    evidence_source_url=attr.evidence_source_url,
                    product_match_confidence=getattr(attr, "product_match_confidence", 1.0),
                    attribute_confidence=getattr(attr, "attribute_confidence", 1.0),
                    confidence=attr.confidence,
                    supporting_text=attr.supporting_text,
                    source_type=attr.search_provenance.get("source_type"),
                    search_provenance=attr.search_provenance,
                    metadata=attr.metadata,
                )
            )

        # Need at least 2 usable values to have a conflict
        if len(conflict_values) < 2:
            continue

        # Check if all usable values are identical
        distinct_values = {cv.normalized_value or cv.value for cv in conflict_values}
        if len(distinct_values) <= 1:
            continue

        # Sort deterministically: by evidence_source_url
        conflict_values.sort(key=lambda cv: cv.evidence_source_url)

        conflicts.append(
            AttributeConflict(
                attribute_name=group_name,
                values=conflict_values,
                conflict_type=ConflictType.CONFLICT,
            )
        )

    return conflicts
