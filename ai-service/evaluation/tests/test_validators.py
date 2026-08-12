"""
PRISM — Validator Unit Tests
=============================
Owner: P3
Phase: 3

Tests for every function in evaluation/validators.py.

Run with:
    cd ai-service
    pytest evaluation/tests/test_validators.py -v

Design rules:
- No LLM calls
- No external services
- No file I/O
- Pure input → output verification
- Each test has a single clear assertion reason
"""

import pytest
from evaluation.validators import (
    KNOWN_PLACEHOLDERS,
    OBSERVED_UOMS,
    is_placeholder,
    normalize_whitespace,
    validate_uom,
    validate_character_limit,
    validate_lov,
    compare_exact,
    compare_normalized,
    calculate_completeness,
    calculate_provenance_coverage,
)


# ===========================================================================
# is_placeholder
# ===========================================================================

class TestIsPlaceholder:
    """Tests for is_placeholder() — covering all KNOWN_PLACEHOLDERS and edge cases."""

    # --- Confirmed placeholders from the dataset ---

    def test_e1_brand_placeholder(self):
        assert is_placeholder("-- Unbranded --") is True

    def test_unilog_brand_placeholder(self):
        assert is_placeholder("-- No Unilog Brand --") is True

    def test_dib_brand_placeholder(self):
        assert is_placeholder("-- No DIB Brand --") is True

    def test_dash_placeholder(self):
        """'-' is observed as unknown-distributor placeholder in Part_Manuf."""
        assert is_placeholder("-") is True

    # --- All entries in KNOWN_PLACEHOLDERS must be detected ---

    def test_all_known_placeholders_detected(self):
        """Every entry in KNOWN_PLACEHOLDERS must trigger is_placeholder()."""
        for p in KNOWN_PLACEHOLDERS:
            assert is_placeholder(p) is True, f"Expected placeholder: {p!r}"

    # --- Whitespace variants ---

    def test_placeholder_with_leading_whitespace(self):
        assert is_placeholder("  -- Unbranded --") is True

    def test_placeholder_with_trailing_whitespace(self):
        assert is_placeholder("-- Unbranded --  ") is True

    def test_placeholder_with_surrounding_whitespace(self):
        assert is_placeholder("  -- No Unilog Brand --  ") is True

    def test_dash_with_surrounding_whitespace(self):
        assert is_placeholder("  -  ") is True

    # --- None and empty ---

    def test_none_is_placeholder(self):
        assert is_placeholder(None) is True

    def test_empty_string_is_placeholder(self):
        assert is_placeholder("") is True

    def test_whitespace_only_is_placeholder(self):
        assert is_placeholder("   ") is True

    # --- Real values — must NOT be flagged as placeholder ---

    def test_real_brand_milwaukee(self):
        assert is_placeholder("Milwaukee") is False

    def test_real_material_steel(self):
        assert is_placeholder("Steel") is False

    def test_real_brand_trex(self):
        assert is_placeholder("TREX") is False

    def test_real_brand_schumacher(self):
        """DIB_Brand = 'Schumacher' is the only real brand in row 39 — must not be placeholder."""
        assert is_placeholder("Schumacher") is False

    def test_real_brand_ajm(self):
        """E1_Brand = 'AJM' in row 27 is a real brand abbreviation — must not be placeholder."""
        assert is_placeholder("AJM") is False

    def test_double_dash_alone_is_placeholder(self):
        """'-' is a placeholder but '--' alone (double dash) is not in KNOWN_PLACEHOLDERS."""
        # This documents that we match exactly — if '--' is ever observed as a placeholder,
        # it must be explicitly added to KNOWN_PLACEHOLDERS.
        assert is_placeholder("--") is False

    def test_na_string_is_not_placeholder(self):
        """'N/A' is not in KNOWN_PLACEHOLDERS — must not auto-detect."""
        assert is_placeholder("N/A") is False

    def test_unknown_string_is_not_placeholder(self):
        """'Unknown' is not in KNOWN_PLACEHOLDERS."""
        assert is_placeholder("Unknown") is False

    def test_no_string_is_not_placeholder(self):
        """'No' alone is not a placeholder."""
        assert is_placeholder("No") is False

    def test_does_not_modify_value(self):
        """is_placeholder() must not mutate the input string."""
        original = "  -- Unbranded --  "
        _ = is_placeholder(original)
        assert original == "  -- Unbranded --  "


# ===========================================================================
# normalize_whitespace
# ===========================================================================

class TestNormalizeWhitespace:
    """Tests for normalize_whitespace()."""

    def test_internal_spaces_collapsed(self):
        assert normalize_whitespace("  Steel  Pipe  ") == "Steel Pipe"

    def test_leading_trailing_stripped(self):
        assert normalize_whitespace("  Steel  ") == "Steel"

    def test_single_word_unchanged(self):
        assert normalize_whitespace("Steel") == "Steel"

    def test_multiple_internal_spaces(self):
        assert normalize_whitespace("a   b   c") == "a b c"

    def test_none_returns_none(self):
        assert normalize_whitespace(None) is None

    def test_empty_string_returns_none(self):
        assert normalize_whitespace("") is None

    def test_whitespace_only_returns_none(self):
        assert normalize_whitespace("    ") is None

    def test_tab_collapsed(self):
        assert normalize_whitespace("Steel\tPipe") == "Steel Pipe"

    def test_newline_collapsed(self):
        assert normalize_whitespace("Steel\nPipe") == "Steel Pipe"


# ===========================================================================
# validate_uom
# ===========================================================================

class TestValidateUom:
    """Tests for validate_uom()."""

    # --- Observed UOMs from the dataset ---

    def test_inches_valid(self):
        assert validate_uom("in") is True

    def test_volts_valid(self):
        assert validate_uom("V") is True

    def test_amps_valid(self):
        assert validate_uom("A") is True

    def test_hertz_valid(self):
        assert validate_uom("Hz") is True

    def test_horsepower_valid(self):
        assert validate_uom("hp") is True

    def test_decibel_a_valid(self):
        assert validate_uom("dBA") is True

    def test_awg_valid(self):
        assert validate_uom("AWG") is True

    def test_deg_f_with_space_valid(self):
        """'deg F' is a two-token UOM observed in the dataset (row 39)."""
        assert validate_uom("deg F") is True

    def test_percent_valid(self):
        """'%' used for UV Protection Rating (row 122)."""
        assert validate_uom("%") is True

    def test_millimeter_valid(self):
        assert validate_uom("mm") is True

    def test_gauge_valid(self):
        assert validate_uom("ga") is True

    # --- Invalid UOMs ---

    def test_unknown_uom_rejected(self):
        assert validate_uom("BOGUS_UNIT") is False

    def test_uppercase_inches_rejected(self):
        """UOM matching is case-sensitive — 'IN' is not the same as 'in'."""
        assert validate_uom("IN") is False

    def test_spelled_out_inches_rejected(self):
        """'inches' is not in OBSERVED_UOMS — only the abbreviation 'in' is."""
        assert validate_uom("inches") is False

    def test_fake_uom_rejected(self):
        assert validate_uom("ZZZZ") is False

    # --- Absent UOM — must be treated as valid ---

    def test_none_is_valid(self):
        """Absent UOM is valid — not all attributes carry a unit."""
        assert validate_uom(None) is True

    def test_empty_string_is_valid(self):
        assert validate_uom("") is True

    # --- Custom allowed_uoms injection ---

    def test_custom_allowed_set_accepts_member(self):
        assert validate_uom("in", allowed_uoms={"in", "ft", "mm"}) is True

    def test_custom_allowed_set_rejects_non_member(self):
        """'ft' is in OBSERVED_UOMS but NOT in the custom set — must be rejected."""
        assert validate_uom("ft", allowed_uoms={"in", "mm"}) is False

    def test_custom_allowed_set_still_accepts_none(self):
        assert validate_uom(None, allowed_uoms={"in", "ft"}) is True

    def test_observed_uoms_constant_not_empty(self):
        """OBSERVED_UOMS must contain at least the most common units."""
        assert "in" in OBSERVED_UOMS
        assert "V" in OBSERVED_UOMS
        assert "A" in OBSERVED_UOMS
        assert "mm" in OBSERVED_UOMS
        assert "deg F" in OBSERVED_UOMS


# ===========================================================================
# validate_character_limit
# ===========================================================================

class TestValidateCharacterLimit:
    """Tests for validate_character_limit()."""

    def test_short_value_within_limit(self):
        assert validate_character_limit("Steel", 100) is True

    def test_value_exactly_at_limit(self):
        assert validate_character_limit("Steel", 5) is True  # len("Steel") == 5

    def test_value_one_over_limit(self):
        assert validate_character_limit("Steel!", 5) is False  # len("Steel!") == 6

    def test_long_value_exceeds_limit(self):
        long_desc = "A" * 201
        assert validate_character_limit(long_desc, 200) is False

    def test_long_value_within_limit(self):
        long_desc = "A" * 200
        assert validate_character_limit(long_desc, 200) is True

    def test_none_is_compliant(self):
        assert validate_character_limit(None, 10) is True

    def test_empty_string_at_zero_limit(self):
        assert validate_character_limit("", 0) is True

    def test_empty_string_at_positive_limit(self):
        assert validate_character_limit("", 100) is True

    def test_single_char_within_limit(self):
        assert validate_character_limit("A", 1) is True

    def test_single_char_over_zero_limit(self):
        assert validate_character_limit("A", 0) is False


# ===========================================================================
# validate_lov
# ===========================================================================

class TestValidateLov:
    """Tests for validate_lov() — case-sensitive, no fuzzy matching."""

    LOV = {"Steel", "Aluminum", "Plastic", "Composite"}

    def test_valid_value_exact_match(self):
        assert validate_lov("Steel", self.LOV) is True

    def test_another_valid_value(self):
        assert validate_lov("Aluminum", self.LOV) is True

    def test_invalid_value_not_in_lov(self):
        assert validate_lov("Wood", self.LOV) is False

    def test_case_sensitive_lowercase_rejected(self):
        """'steel' != 'Steel' — LOV matching is case-sensitive."""
        assert validate_lov("steel", self.LOV) is False

    def test_case_sensitive_uppercase_rejected(self):
        assert validate_lov("STEEL", self.LOV) is False

    def test_none_is_valid(self):
        """None = missing field, not an LOV violation. Check completeness separately."""
        assert validate_lov(None, self.LOV) is True

    def test_empty_lov_rejects_any_value(self):
        assert validate_lov("Steel", set()) is False

    def test_empty_lov_accepts_none(self):
        assert validate_lov(None, set()) is True

    def test_partial_match_rejected(self):
        """'Stain' is not 'Stainless Steel' — no prefix matching."""
        assert validate_lov("Stain", {"Stainless Steel", "Steel"}) is False


# ===========================================================================
# compare_exact
# ===========================================================================

class TestCompareExact:
    """Tests for compare_exact()."""

    def test_identical_strings(self):
        assert compare_exact("Steel", "Steel") is True

    def test_different_strings(self):
        assert compare_exact("Steel", "Aluminum") is False

    def test_none_none(self):
        assert compare_exact(None, None) is True

    def test_none_vs_string(self):
        assert compare_exact(None, "Steel") is False

    def test_string_vs_none(self):
        assert compare_exact("Steel", None) is False

    def test_empty_vs_empty(self):
        assert compare_exact("", "") is True

    def test_empty_vs_none(self):
        """Empty string is not the same as absent (None)."""
        assert compare_exact("", None) is False

    def test_case_sensitive(self):
        assert compare_exact("steel", "Steel") is False

    def test_whitespace_significant(self):
        """compare_exact does NOT normalize whitespace."""
        assert compare_exact("Steel Pipe", "Steel  Pipe") is False


# ===========================================================================
# compare_normalized
# ===========================================================================

class TestCompareNormalized:
    """Tests for compare_normalized() — whitespace-insensitive comparison."""

    def test_identical_strings(self):
        assert compare_normalized("Steel", "Steel") is True

    def test_different_strings(self):
        assert compare_normalized("Steel", "Aluminum") is False

    def test_whitespace_normalized(self):
        assert compare_normalized("Steel  Pipe", "Steel Pipe") is True

    def test_leading_trailing_ignored(self):
        assert compare_normalized("  Steel  ", "Steel") is True

    def test_none_none(self):
        assert compare_normalized(None, None) is True

    def test_none_vs_string(self):
        assert compare_normalized(None, "Steel") is False

    def test_case_still_matters(self):
        """compare_normalized does NOT normalize case — only whitespace."""
        assert compare_normalized("steel", "Steel") is False


# ===========================================================================
# calculate_completeness
# ===========================================================================

class TestCalculateCompleteness:
    """Tests for calculate_completeness()."""

    def test_fully_populated(self):
        result = calculate_completeness({"a", "b", "c"}, {"a", "b", "c"})
        assert result == 1.0

    def test_two_thirds_populated(self):
        result = calculate_completeness({"a", "b", "c"}, {"a", "b"})
        assert abs(result - 2 / 3) < 1e-9

    def test_none_populated(self):
        result = calculate_completeness({"a", "b"}, set())
        assert result == 0.0

    def test_empty_required_returns_one(self):
        """No required fields = vacuously complete."""
        result = calculate_completeness(set(), set())
        assert result == 1.0

    def test_extra_populated_fields_ignored(self):
        """Fields populated beyond the required set do not inflate the score."""
        result = calculate_completeness({"a"}, {"a", "b", "c"})
        assert result == 1.0

    def test_partial_overlap(self):
        result = calculate_completeness({"a", "b", "c", "d"}, {"a", "c"})
        assert result == 0.5


# ===========================================================================
# calculate_provenance_coverage
# ===========================================================================

class TestCalculateProvenanceCoverage:
    """Tests for calculate_provenance_coverage()."""

    def test_full_coverage(self):
        result = calculate_provenance_coverage({"a", "b"}, {"a", "b"})
        assert result == 1.0

    def test_half_coverage(self):
        result = calculate_provenance_coverage({"a", "b"}, {"a"})
        assert result == 0.5

    def test_no_coverage(self):
        result = calculate_provenance_coverage({"a", "b"}, set())
        assert result == 0.0

    def test_empty_requires_returns_one(self):
        result = calculate_provenance_coverage(set(), set())
        assert result == 1.0
