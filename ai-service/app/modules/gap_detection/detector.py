"""Attribute Gap Detection deterministic service.

Compares expected product attributes against extracted, validated,
and resolved attribute results to identify gaps. Pure functions only —
no external calls, no LLM, no side effects.

This module does NOT:
- Call LLM or any external service
- Resolve conflicts
- Extract new attributes
- Call the web acquisition service or any web service
- Modify the original extracted attributes, validation results,
  conflicts, or resolution results
- Perform additional web searches
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
)
from app.modules.attribute_extraction.models import (
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.gap_detection.models import (
    ExpectedAttribute,
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)

_MULTISPACE = re.compile(r"[ \t]+")
_WHITESPACE_SEP = re.compile(r"[\s]+")
_TRAILING_UNDERSCORES = re.compile(r"_+")


# ---------------------------------------------------------------------------
# Name normalization (same logic as conflict_detector)
# ---------------------------------------------------------------------------

def _normalize_attribute_name(name: str) -> str:
    """Normalize attribute name for grouping."""
    normalized = name.strip()
    normalized = _MULTISPACE.sub(" ", normalized)
    normalized = normalized.lower()
    normalized = _WHITESPACE_SEP.sub("_", normalized)
    normalized = _TRAILING_UNDERSCORES.sub("_", normalized)
    normalized = normalized.strip("_")
    return normalized


# ---------------------------------------------------------------------------
# Value usability
# ---------------------------------------------------------------------------

def _usable_value(attr: ExtractedAttribute) -> Optional[str]:
    """Return the best comparable value, or None if unusable."""
    candidate = attr.normalized_value or attr.value
    if candidate is not None and candidate.strip():
        return candidate.strip()
    return None


def _severity_from_expected(expected: ExpectedAttribute) -> GapSeverity:
    """Map attribute requirement or priority to gap severity."""
    if expected.required:
        return GapSeverity.REQUIRED
    if expected.priority:
        p_lower = expected.priority.lower()
        if p_lower == "required":
            return GapSeverity.REQUIRED
        if p_lower == "important":
            return GapSeverity.IMPORTANT
        if p_lower == "optional":
            return GapSeverity.OPTIONAL
    return GapSeverity.OPTIONAL


def _severity_from_required(required: bool) -> GapSeverity:
    """Map attribute requirement to gap severity (legacy fallback)."""
    return GapSeverity.REQUIRED if required else GapSeverity.OPTIONAL


# ---------------------------------------------------------------------------
# Index builders
# ---------------------------------------------------------------------------

def _build_attribute_index(
    attributes: List[ExtractedAttribute],
) -> Dict[str, List[ExtractedAttribute]]:
    """Group extracted attributes by normalized name."""
    index: Dict[str, List[ExtractedAttribute]] = {}
    for attr in attributes:
        key = _normalize_attribute_name(attr.attribute_name)
        index.setdefault(key, []).append(attr)
    return index


def _build_validation_index(
    validation_results: List[AttributeValidationResult],
) -> Dict[str, AttributeValidationResult]:
    """Index validation results by normalized attribute name.

    When multiple validations exist for the same attribute name,
    keep the one with INVALID status if any, else the first.
    """
    index: Dict[str, AttributeValidationResult] = {}
    for vr in validation_results:
        key = _normalize_attribute_name(vr.attribute.attribute_name)
        existing = index.get(key)
        if existing is None:
            index[key] = vr
        elif vr.validation_status == ValidationStatus.INVALID:
            index[key] = vr
    return index


def _build_conflict_index(
    conflicts: List[AttributeConflict],
) -> Dict[str, AttributeConflict]:
    """Index conflicts by normalized attribute name."""
    return {
        _normalize_attribute_name(c.attribute_name): c
        for c in conflicts
    }


def _build_resolution_index(
    resolutions: List[ResolutionResult],
) -> Dict[str, ResolutionResult]:
    """Index resolutions by normalized attribute name."""
    return {
        _normalize_attribute_name(r.attribute_name): r
        for r in resolutions
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_attribute_gaps(
    expected_attributes: List[ExpectedAttribute],
    attributes: List[ExtractedAttribute],
    validation_results: List[AttributeValidationResult],
    conflicts: List[AttributeConflict],
    resolutions: List[ResolutionResult],
) -> GapDetectionResult:
    """Detect gaps between expected and actual product attributes.

    For each expected attribute, evaluates:
    1. Whether an unresolved conflict exists → CONFLICT
    2. Whether validation marks it invalid → INVALID
    3. Whether extraction status is UNCERTAIN → UNCERTAIN
    4. Whether no usable value exists → MISSING

    Precedence: CONFLICT > INVALID > UNCERTAIN > MISSING

    The original extracted attributes, validation results, conflicts,
    and resolutions are NEVER modified.

    Args:
        expected_attributes: List of attributes the system expects.
        attributes: Extracted attributes from the pipeline.
        validation_results: Validation results for extracted attributes.
        conflicts: Detected attribute conflicts.
        resolutions: Resolution results for conflicts.

    Returns:
        GapDetectionResult with detected gaps and aggregate counts.
    """
    if not expected_attributes:
        return GapDetectionResult(
            status=GapDetectionStatus.NO_GAPS,
        )

    attr_index = _build_attribute_index(attributes)
    val_index = _build_validation_index(validation_results)
    conflict_index = _build_conflict_index(conflicts)
    resolution_index = _build_resolution_index(resolutions)

    gaps: List[Gap] = []
    present_count = 0
    missing_count = 0
    uncertain_count = 0
    invalid_count = 0
    conflict_count = 0

    for expected in expected_attributes:
        key = _normalize_attribute_name(expected.name)
        severity = _severity_from_expected(expected)

        # Find matching extracted attributes
        matching_attrs = attr_index.get(key, [])

        # Check if any usable value exists among matching attributes
        best_usable: Optional[str] = None
        best_attr: Optional[ExtractedAttribute] = None
        for attr in matching_attrs:
            uv = _usable_value(attr)
            if uv is not None:
                # Prefer higher confidence
                if best_attr is None or attr.confidence > best_attr.confidence:
                    best_usable = uv
                    best_attr = attr

        # Check conflict status
        conflict = conflict_index.get(key)
        resolution = resolution_index.get(key)

        has_unresolved_conflict = (
            conflict is not None
            and (
                resolution is None
                or resolution.status != ResolutionStatus.RESOLVED
            )
        )

        # Check validation status
        validation = val_index.get(key)
        is_invalid = (
            validation is not None
            and validation.validation_status == ValidationStatus.INVALID
        )

        # Check extraction uncertainty
        has_uncertain = any(
            a.status == ExtractionStatus.UNCERTAIN
            for a in matching_attrs
        )

        # Determine gap type with precedence
        # CONFLICT > INVALID > UNCERTAIN > MISSING
        if has_unresolved_conflict:
            conflict_count += 1
            gaps.append(Gap(
                attribute_name=expected.name,
                gap_type=GapType.CONFLICT,
                severity=severity,
                reason=f"Unresolved conflict for '{expected.name}'",
                current_value=best_usable,
                evidence_source_url=(
                    best_attr.evidence_source_url if best_attr else None
                ),
                source_type=(
                    best_attr.search_provenance.get("source_type")
                    if best_attr else None
                ),
                search_provenance=(
                    dict(best_attr.search_provenance) if best_attr else None
                ),
                metadata={
                    "conflict_values_count": len(conflict.values),
                },
            ))
        elif is_invalid:
            invalid_count += 1
            error_summary = "; ".join(validation.errors[:3])
            gaps.append(Gap(
                attribute_name=expected.name,
                gap_type=GapType.INVALID,
                severity=severity,
                reason=f"Validation failed for '{expected.name}': {error_summary}",
                current_value=best_usable,
                evidence_source_url=(
                    best_attr.evidence_source_url if best_attr else None
                ),
                source_type=(
                    best_attr.search_provenance.get("source_type")
                    if best_attr else None
                ),
                search_provenance=(
                    dict(best_attr.search_provenance) if best_attr else None
                ),
                metadata={
                    "validation_errors": list(validation.errors),
                    "validation_warnings": list(validation.warnings),
                },
            ))
        elif has_uncertain:
            uncertain_count += 1
            gaps.append(Gap(
                attribute_name=expected.name,
                gap_type=GapType.UNCERTAIN,
                severity=severity,
                reason=f"Extraction uncertain for '{expected.name}'",
                current_value=best_usable,
                evidence_source_url=(
                    best_attr.evidence_source_url if best_attr else None
                ),
                source_type=(
                    best_attr.search_provenance.get("source_type")
                    if best_attr else None
                ),
                search_provenance=(
                    dict(best_attr.search_provenance) if best_attr else None
                ),
                metadata={},
            ))
        elif best_usable is None:
            missing_count += 1
            gaps.append(Gap(
                attribute_name=expected.name,
                gap_type=GapType.MISSING,
                severity=severity,
                reason=f"No usable value found for '{expected.name}'",
                current_value=None,
                evidence_source_url=None,
                source_type=None,
                search_provenance=None,
                metadata={},
            ))
        else:
            present_count += 1

    # Determine overall status
    if not gaps:
        status = GapDetectionStatus.NO_GAPS
    else:
        status = GapDetectionStatus.HAS_GAPS

    return GapDetectionResult(
        gaps=gaps,
        total_expected=len(expected_attributes),
        present_count=present_count,
        missing_count=missing_count,
        uncertain_count=uncertain_count,
        invalid_count=invalid_count,
        conflict_count=conflict_count,
        status=status,
    )
