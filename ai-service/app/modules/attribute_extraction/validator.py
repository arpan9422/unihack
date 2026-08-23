"""Attribute Validation deterministic service.

Validates extracted attributes against structural and provenance rules.
Pure functions only — no external calls, no LLM, no side effects.

This module does NOT:
- Call LLM or any external service
- Modify, repair, enrich, or infer attribute values
- Convert units
- Recalculate confidence
- Deduplicate attributes
- Resolve conflicts
"""
from __future__ import annotations

import json
import logging
from enum import Enum
from typing import Any, List, Optional

from pydantic import BaseModel, Field

from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.evidence_acquisition.models import EvidenceItem

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Validation status enum
# ---------------------------------------------------------------------------

class ValidationStatus(str, Enum):
    """Result status of attribute validation."""

    VALID = "valid"
    INVALID = "invalid"
    WARNING = "warning"


# ---------------------------------------------------------------------------
# Validation result contract
# ---------------------------------------------------------------------------

class AttributeValidationResult(BaseModel):
    """Deterministic validation result for a single attribute.

    Contains the original attribute unchanged, validation status,
    and human-readable errors/warnings. All fields are serializable
    and checkpoint-safe.
    """

    attribute: ExtractedAttribute = Field(
        ...,
        description="The original attribute, unchanged",
    )
    is_valid: bool = Field(
        description="Whether the attribute passed all required checks",
    )
    validation_status: ValidationStatus = Field(
        description="Overall validation status",
    )
    errors: List[str] = Field(
        default_factory=list,
        description="Deterministic, human-readable validation errors",
    )
    warnings: List[str] = Field(
        default_factory=list,
        description="Deterministic, human-readable validation warnings",
    )


# ---------------------------------------------------------------------------
# Internal validation helpers
# ---------------------------------------------------------------------------

def _is_whitespace_only(value: Optional[str]) -> bool:
    """Check if a string is None, empty, or whitespace-only."""
    return value is None or value.strip() == ""


def _validate_url(url: str) -> bool:
    """Check if a URL has a valid http/https scheme."""
    return url.startswith(("http://", "https://"))


def _is_json_serializable(obj: Any) -> bool:
    """Check if an object can be serialized to JSON."""
    try:
        json.dumps(obj, default=str)
        return True
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_attribute(
    attribute: ExtractedAttribute,
    evidence: Optional[EvidenceItem] = None,
) -> AttributeValidationResult:
    """Deterministically validate an extracted attribute.

    Checks structural validity, provenance integrity, and optional
    evidence correspondence. The original attribute is never modified.

    Args:
        attribute: The extracted attribute to validate.
        evidence: Optional evidence item for correspondence check.

    Returns:
        AttributeValidationResult with status, errors, and warnings.
    """
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Attribute name
    if not attribute.attribute_name or not attribute.attribute_name.strip():
        errors.append("attribute name is empty or whitespace-only")

    # 2. Value
    if attribute.value is not None and attribute.value.strip() == "":
        errors.append("attribute value is empty")
    elif attribute.value is None:
        warnings.append("attribute value is missing")

    # 3. normalized_value
    if attribute.normalized_value is not None and attribute.normalized_value.strip() == "":
        errors.append("normalized_value is empty")

    # 4. Confidence
    if not (0.0 <= attribute.confidence <= 1.0):
        errors.append(
            f"confidence {attribute.confidence} is out of range [0.0, 1.0]"
        )

    # 5. Evidence source URL
    if not attribute.evidence_source_url:
        errors.append("evidence_source_url is missing")
    elif not _validate_url(attribute.evidence_source_url):
        errors.append(
            f"evidence_source_url does not use http/https scheme: {attribute.evidence_source_url}"
        )

    # 6. Evidence correspondence
    if evidence is not None:
        if attribute.evidence_source_url != evidence.source_url:
            errors.append(
                f"evidence_source_url mismatch: attribute={attribute.evidence_source_url} evidence={evidence.source_url}"
            )

    # 7. Supporting text
    if attribute.supporting_text is not None:
        if attribute.supporting_text.strip() == "":
            errors.append("supporting_text is empty")
    else:
        warnings.append("supporting_text is missing")

    # 8. Provenance serializability
    if not _is_json_serializable(attribute.search_provenance):
        errors.append("search_provenance is not JSON-serializable")
    if not _is_json_serializable(attribute.metadata):
        errors.append("metadata is not JSON-serializable")

    # 9. Extraction status — respect existing status, do not modify
    # FAILED status is structurally invalid per extraction semantics
    if attribute.status == ExtractionStatus.FAILED:
        errors.append("extraction status is FAILED")

    # 10. Semantic Confidence Threshold
    # If the LLM assigned a low attribute_confidence, it means the value
    # does not conceptually belong to the product category (e.g. Voltage for a wooden board)
    attr_conf = getattr(attribute, "attribute_confidence", 1.0)
    if attr_conf < 0.6:
        errors.append(f"semantic attribute_confidence ({attr_conf}) is below threshold of 0.6")
        
    # 11. Product Match Confidence Threshold
    # If the LLM assigned a low product_match_confidence, it means the source text
    # is likely describing a completely different product on the page (e.g. related items)
    prod_match_conf = getattr(attribute, "product_match_confidence", 1.0)
    if prod_match_conf < 0.6:
        errors.append(f"semantic product_match_confidence ({prod_match_conf}) is below threshold of 0.6")

    # 12. Overall Extraction Confidence Threshold
    if attribute.confidence < 0.6:
        errors.append(f"overall extraction confidence ({attribute.confidence}) is below threshold of 0.6")

    # Determine overall status
    if errors:
        is_valid = False
        validation_status = ValidationStatus.INVALID
    elif warnings:
        is_valid = True
        validation_status = ValidationStatus.WARNING
    else:
        is_valid = True
        validation_status = ValidationStatus.VALID

    return AttributeValidationResult(
        attribute=attribute,
        is_valid=is_valid,
        validation_status=validation_status,
        errors=errors,
        warnings=warnings,
    )


def validate_attributes(
    attributes: List[ExtractedAttribute],
    evidence_items: Optional[List[EvidenceItem]] = None,
) -> List[AttributeValidationResult]:
    """Validate a list of extracted attributes sequentially.

    Applies validate_attribute() deterministically to each item.
    Preserves order. Builds an evidence index for correspondence checks.

    Args:
        attributes: List of extracted attributes to validate.
        evidence_items: Optional evidence items for correspondence checks.

    Returns:
        List of AttributeValidationResults preserving input order.
    """
    evidence_index = {}
    if evidence_items:
        for ev in evidence_items:
            evidence_index[ev.source_url] = ev

    results: List[AttributeValidationResult] = []
    for attr in attributes:
        evidence = evidence_index.get(attr.evidence_source_url)
        results.append(validate_attribute(attr, evidence))

    return results
