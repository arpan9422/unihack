"""
PRISM — Value Normalizers
==========================
Owner: P3
Phase: 0 skeleton — function signatures only. Logic implemented in Phase 3.

Normalizers are pure transformations applied before comparison or storage.
They must NOT call LLMs or external services.
"""

from __future__ import annotations

from typing import Optional


def normalize_decimal_to_fraction(value: Optional[str]) -> Optional[str]:
    """
    Convert a decimal inch value to the Unilog-approved fraction representation.

    Source: decimal/fraction lookup table in reference files.

    Examples (from 04_DATA_AND_GROUND_TRUTH.md):
        "0.5 in" → "1/2 in"
        "50.25 in" → "50-1/4 in"

    TODO: implement once the decimal/fraction lookup artifact is provided.

    Args:
        value: A measurement string that may contain a decimal inch value.

    Returns:
        Fraction-form string, or the original value if no conversion applies.
    """
    raise NotImplementedError(
        "normalize_decimal_to_fraction: to be implemented in Phase 3 "
        "once the decimal/fraction lookup artifact is available."
    )


def normalize_brand(value: Optional[str], approved_brands: list[str]) -> Optional[str]:
    """
    Normalize a brand string against the approved manufacturer/brand list.

    If value is a known placeholder, return None.
    If value is an exact match, return it unchanged.
    If value is a near-match (case-insensitive), return the approved form.

    TODO: CONFIRM WITH TEAM — whether fuzzy matching is permitted for brand normalization
          or whether only exact/case-insensitive match is allowed.

    Args:
        value: The raw brand string from extraction.
        approved_brands: The controlled list of approved brand values.

    Returns:
        Normalized brand string, or None if placeholder.
    """
    raise NotImplementedError(
        "normalize_brand: to be implemented in Phase 3 "
        "once the manufacturer/brand list artifact is provided."
    )


def normalize_field_casing(value: Optional[str], rule: str) -> Optional[str]:
    """
    Apply the casing rule required by Unilog content guidelines.

    Rules (TODO: CONFIRM exact rules from guidelines):
        "title_case" — Title Case
        "upper" — UPPER CASE
        "lower" — lower case
        "sentence" — Sentence case

    Args:
        value: The raw string.
        rule: One of the supported casing rules.

    Returns:
        Cased string, or None if input is None.
    """
    raise NotImplementedError(
        "normalize_field_casing: to be implemented in Phase 3 "
        "once Unilog content guidelines are loaded."
    )
