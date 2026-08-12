"""
PRISM — Deterministic Validators
==================================
Owner: P3
Phase: 3 — Implemented

All functions in this module are:
- pure (no side effects)
- deterministic (same input always same output)
- LLM-free
- independently unit-testable

Business rule assumptions that still require external confirmation are
marked with:  # TODO: CONFIRM WITH TEAM

Do not add LLM calls here. If a rule requires judgment, surface it via
a ValidationWarning or set needs_human_review = True.
"""

from __future__ import annotations

from typing import Collection, FrozenSet, Optional


# ---------------------------------------------------------------------------
# Placeholder detection
# ---------------------------------------------------------------------------

#: Known placeholder strings observed in the actual Unilog dataset.
#: Sources:
#:   - 01_ACTUAL_DATASET_OVERVIEW.md (brand field placeholders)
#:   - 05_GOLDEN_SAMPLE_20.json row 39 (Part_Manuf = "-")
#:
#: Matching is performed AFTER stripping surrounding whitespace.
#: The original value is never modified.
#:
#: To add a new placeholder: append to this set. Do NOT scatter
#: placeholder checks across the codebase.
KNOWN_PLACEHOLDERS: FrozenSet[str] = frozenset(
    {
        "-- Unbranded --",
        "-- No Unilog Brand --",
        "-- No DIB Brand --",
        "-",
    }
)


def is_placeholder(value: Optional[str]) -> bool:
    """
    Return True if the value is a known placeholder or effectively empty.

    Treats the following as placeholder/missing:
    - None
    - empty string or whitespace-only string
    - any string in KNOWN_PLACEHOLDERS (after whitespace stripping)

    Comparison is performed after stripping surrounding whitespace.
    The original value is NOT modified by this function.

    Args:
        value: The attribute value to check. May be None.

    Returns:
        True if the value should be treated as missing/empty.

    Examples:
        >>> is_placeholder("-- Unbranded --")
        True
        >>> is_placeholder("  -- No Unilog Brand --  ")
        True
        >>> is_placeholder("-")
        True
        >>> is_placeholder("Milwaukee")
        False
        >>> is_placeholder("Steel")
        False
        >>> is_placeholder(None)
        True
        >>> is_placeholder("")
        True
        >>> is_placeholder("   ")
        True
    """
    if value is None:
        return True
    stripped = value.strip()
    if not stripped:
        return True
    return stripped in KNOWN_PLACEHOLDERS


# ---------------------------------------------------------------------------
# String normalizers
# ---------------------------------------------------------------------------

def normalize_whitespace(value: Optional[str]) -> Optional[str]:
    """
    Strip leading/trailing whitespace and collapse internal whitespace runs
    to a single space.

    Returns None if the input is None or becomes empty after normalization.

    Args:
        value: The string to normalize.

    Returns:
        Normalized string, or None if result would be empty.

    Examples:
        >>> normalize_whitespace("  Steel  Pipe  ")
        'Steel Pipe'
        >>> normalize_whitespace("Steel")
        'Steel'
        >>> normalize_whitespace(None)
        None
        >>> normalize_whitespace("   ")
        None
        >>> normalize_whitespace("")
        None
    """
    if value is None:
        return None
    normalized = " ".join(value.split())
    return normalized if normalized else None


# ---------------------------------------------------------------------------
# UOM validation
# ---------------------------------------------------------------------------

#: Unit abbreviations observed in the actual 200-row delivery dataset.
#: Source: 04_OBSERVED_ATTRIBUTES_AND_UOM.md
#:
#: !! IMPORTANT !!
#: These are OBSERVED dataset UOMs, NOT the authoritative Unilog UOM standard.
#: - Do NOT treat every value here as officially sanctioned.
#: - When the official Unilog UOM list becomes available, pass it as
#:   the `allowed_uoms` argument to validate_uom() to override this set.
#: - The set name intentionally does NOT say "OFFICIAL" or "APPROVED".
OBSERVED_UOMS: FrozenSet[str] = frozenset(
    {
        # Length / dimension
        "in", "ft", "mm", "cm", "m", "mil",
        # Area
        "sq-ft", "sq-m",
        # Volume / capacity
        "cu-ft", "mL", "gal",
        # Electrical — voltage, current, power, frequency, resistance
        "V", "VAC", "kV",
        "A", "kA",
        "W", "kW",
        "Hz", "MHz",
        "Ah",
        "AWG",
        "Ohm", "Ohm/100 m", "Ohm/1000 ft",
        # Light / colour
        "Lumens", "K", "deg",
        # Sound
        "dB", "dBA",
        # Time
        "hr", "min", "s",
        # Rotational / motion speed
        "rpm", "bpm", "spm", "ipm", "mph", "cfm",
        # Mechanical
        "hp", "lb", "in-lb", "ft-lb", "psi",
        # Thermal
        "deg F", "deg C", "Btu/hr",
        # Gauge / other
        "ga", "ph", "%", "perm",
    }
)


def validate_uom(
    uom: Optional[str],
    allowed_uoms: Optional[Collection[str]] = None,
) -> bool:
    """
    Return True if the UOM is present in the allowed set, or if absent.

    An absent UOM (None or empty string) is valid — not all attribute
    fields carry a unit of measure.

    Args:
        uom: The unit of measure string to validate. May be None.
        allowed_uoms: Collection of approved UOM strings to validate against.
                      If None, uses OBSERVED_UOMS (observed from dataset).
                      Pass the authoritative Unilog UOM list here once available.

    Returns:
        True if the UOM is valid or absent.

    Examples:
        >>> validate_uom("in")
        True
        >>> validate_uom("in", allowed_uoms={"in", "ft", "mm"})
        True
        >>> validate_uom("ft", allowed_uoms={"in", "mm"})
        False
        >>> validate_uom("BOGUS_UNIT")
        False
        >>> validate_uom(None)
        True
        >>> validate_uom("")
        True
    """
    if uom is None or uom == "":
        return True
    effective_allowed = allowed_uoms if allowed_uoms is not None else OBSERVED_UOMS
    return uom in effective_allowed


# ---------------------------------------------------------------------------
# Character limit validation
# ---------------------------------------------------------------------------

def validate_character_limit(value: Optional[str], limit: int) -> bool:
    """
    Return True if the string length does not exceed the specified limit.

    None is treated as compliant (no content = no violation).
    Empty string has length 0 and is compliant with any positive limit.

    Args:
        value: The attribute value to check. None is considered compliant.
        limit: Maximum allowed character count (inclusive).

    Returns:
        True if compliant.

    TODO: CONFIRM WITH TEAM — exact character limits per field.
          Source: Unilog content guidelines (not yet loaded).
          This function validates against whatever limit the caller supplies.

    Examples:
        >>> validate_character_limit("Steel", 10)
        True
        >>> validate_character_limit("Steel", 5)
        True
        >>> validate_character_limit("Steel!", 5)
        False
        >>> validate_character_limit(None, 5)
        True
        >>> validate_character_limit("", 0)
        True
    """
    if value is None:
        return True
    return len(value) <= limit


# ---------------------------------------------------------------------------
# LOV (List of Values) validation
# ---------------------------------------------------------------------------

def validate_lov(
    value: Optional[str],
    allowed_values: Collection[str],
) -> bool:
    """
    Return True if the value is in the allowed controlled vocabulary.

    Comparison is CASE-SENSITIVE. Do NOT apply fuzzy matching for LOV fields —
    an off-by-one character is an error, not a near-miss.

    None is treated as valid: a missing field is not an LOV violation.
    Use calculate_completeness() separately to detect missing required fields.

    Args:
        value: The attribute value to check.
        allowed_values: The complete approved vocabulary for this field.
                        MUST come from an official source (Unilog LOV files).
                        Do not invent allowed-value sets from observed data alone.

    Returns:
        True if the value is None or present in allowed_values.

    Examples:
        >>> validate_lov("Steel", {"Steel", "Aluminum", "Plastic"})
        True
        >>> validate_lov("steel", {"Steel", "Aluminum"})   # case-sensitive
        False
        >>> validate_lov(None, {"Steel", "Aluminum"})
        True
        >>> validate_lov("Wood", {"Steel", "Aluminum"})
        False
    """
    if value is None:
        return True
    return value in allowed_values


# ---------------------------------------------------------------------------
# Comparison functions
# ---------------------------------------------------------------------------

def compare_exact(expected: Optional[str], actual: Optional[str]) -> bool:
    """
    Return True if expected and actual are byte-identical strings.

    None == None evaluates to True.
    None != "" (absence is not the same as an empty string).

    Args:
        expected: Ground-truth value.
        actual:   System-produced value.

    Returns:
        True if both are equal (including both None).
    """
    return expected == actual


def compare_normalized(
    expected: Optional[str],
    actual: Optional[str],
) -> bool:
    """
    Return True if expected and actual are equal after whitespace normalization.

    Does NOT apply unit normalization or semantic transformation.
    Use normalize_unit() first if the field requires UOM normalization.

    Args:
        expected: Ground-truth value (will be whitespace-normalized).
        actual:   System-produced value (will be whitespace-normalized).

    Returns:
        True if the whitespace-normalized strings are equal.
    """
    return normalize_whitespace(expected) == normalize_whitespace(actual)


# ---------------------------------------------------------------------------
# Aggregate metric helpers
# ---------------------------------------------------------------------------

def calculate_completeness(
    required_fields: Collection[str],
    populated_fields: Collection[str],
) -> float:
    """
    Return the fraction of required fields that have a non-placeholder value.

    Formula: |required ∩ populated| / |required|
    Returns 1.0 when required_fields is empty (vacuously complete).

    Args:
        required_fields: The full set of field names that are required.
        populated_fields: Field names with non-null, non-placeholder values.

    Returns:
        Completeness score in [0.0, 1.0].

    Examples:
        >>> calculate_completeness({"a", "b", "c"}, {"a", "b"})
        0.6666...
        >>> calculate_completeness(set(), set())
        1.0
        >>> calculate_completeness({"a"}, set())
        0.0
    """
    total = len(required_fields)
    if total == 0:
        return 1.0
    populated_required = len(set(required_fields) & set(populated_fields))
    return populated_required / total


def calculate_provenance_coverage(
    fields_requiring_evidence: Collection[str],
    fields_with_evidence: Collection[str],
) -> float:
    """
    Return the fraction of evidence-required fields that have ≥1 ProvenanceEntry.

    Formula: |requiring ∩ evidenced| / |requiring|
    Returns 1.0 when fields_requiring_evidence is empty.

    Args:
        fields_requiring_evidence: Field names that must have source evidence.
        fields_with_evidence: Field names that actually have ProvenanceEntry records.

    Returns:
        Provenance coverage score in [0.0, 1.0].
    """
    total = len(fields_requiring_evidence)
    if total == 0:
        return 1.0
    covered = len(set(fields_requiring_evidence) & set(fields_with_evidence))
    return covered / total
