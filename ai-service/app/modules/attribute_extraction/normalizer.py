"""Attribute Extraction deterministic normalizer.

Normalizes already-extracted attributes by cleaning whitespace,
lowercasing names, and converting separators. Pure functions only —
no external calls, no LLM, no side effects.

This module does NOT:
- Call LLM or any external service
- Perform unit conversion
- Infer missing values
- Deduplicate attributes
- Resolve conflicts
"""
from __future__ import annotations

import re
from typing import List

from app.modules.attribute_extraction.models import ExtractedAttribute

_MULTISPACE = re.compile(r"[ \t]+")
_WHITESPACE_SEP = re.compile(r"[\s]+")
_TRAILING_UNDERSCORES = re.compile(r"_+")
_TRADEMARKS = re.compile(r"[\u2122\u00ae\u00a9]")


def _normalize_text(text: str) -> str:
    """Strip and collapse repeated whitespace to single space."""
    if not text:
        return text
    text = _MULTISPACE.sub(" ", text).strip()
    return text


def _normalize_value(text: str) -> str:
    """Normalize attribute values, especially dimensions and names."""
    if not text:
        return text
    # Strip trademark symbols
    text = _TRADEMARKS.sub("", text)
    # Normalize dimensions: "4' X 65'" or "4'X65'" -> "4' x 65'"
    text = re.sub(r"([0-9\'\"])\s*[xX]\s*([0-9])", r"\1 x \2", text)
    # Re-collapse whitespace that might have been introduced
    return _MULTISPACE.sub(" ", text).strip()


def _normalize_attribute_name(name: str) -> str:
    """Normalize attribute name to lowercase with underscore separators.

    Steps:
    1. Strip leading/trailing whitespace
    2. Collapse repeated whitespace
    3. Lowercase
    4. Replace whitespace with underscores
    5. Collapse repeated underscores
    6. Strip leading/trailing underscores
    """
    normalized = name.strip()
    normalized = _MULTISPACE.sub(" ", normalized)
    normalized = normalized.lower()
    normalized = _WHITESPACE_SEP.sub("_", normalized)
    normalized = _TRAILING_UNDERSCORES.sub("_", normalized)
    normalized = normalized.strip("_")
    return normalized


def normalize_attribute(attribute: ExtractedAttribute) -> ExtractedAttribute:
    """Deterministically normalize an extracted attribute.

    Applies safe text normalization to name, value, normalized_value,
    unit, and supporting_text. Provenance, status, and confidence
    are preserved exactly.

    Args:
        attribute: The extracted attribute to normalize.

    Returns:
        A new ExtractedAttribute with normalized text fields.
    """
    return ExtractedAttribute(
        attribute_name=_normalize_attribute_name(attribute.attribute_name),
        value=_normalize_text(attribute.value) if attribute.value is not None else None,
        normalized_value=(
            _normalize_value(attribute.normalized_value)
            if attribute.normalized_value is not None
            else None
        ),
        unit=_normalize_text(attribute.unit) if attribute.unit is not None else None,
        product_match_confidence=getattr(attribute, "product_match_confidence", 1.0),
        attribute_confidence=getattr(attribute, "attribute_confidence", 1.0),
        confidence=attribute.confidence,
        is_discovered=getattr(attribute, "is_discovered", False),
        status=attribute.status,
        evidence_source_url=attribute.evidence_source_url,
        supporting_text=(
            _normalize_text(attribute.supporting_text)
            if attribute.supporting_text is not None
            else None
        ),
        search_provenance=dict(attribute.search_provenance),
        metadata=dict(attribute.metadata),
    )


def normalize_attributes(
    attributes: List[ExtractedAttribute],
) -> List[ExtractedAttribute]:
    """Normalize a list of extracted attributes.

    Applies normalize_attribute() deterministically to each item.
    Preserves order. Does not deduplicate.

    Args:
        attributes: List of extracted attributes to normalize.

    Returns:
        New list of normalized attributes.
    """
    return [normalize_attribute(attr) for attr in attributes]
