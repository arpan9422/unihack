"""
PRISM — Schema / Parser Unit Tests
====================================
Owner: P3
Phase: 3

Tests for DeliveryAttribute and related Pydantic models in evaluation/schemas.py.

Focus: verify that the attribute parser handles all three forms observed in
05_GOLDEN_SAMPLE_20.json without manufacturing missing keys.

Run with:
    cd ai-service
    pytest evaluation/tests/test_schemas.py -v
"""

import json
import pytest
from pydantic import ValidationError

from evaluation.schemas import (
    DeliveryAttribute,
    AttributeStatus,
    ValidationErrorCode,
    SCHEMA_VERSION,
)


# ===========================================================================
# DeliveryAttribute — the three confirmed structural forms
# ===========================================================================

class TestDeliveryAttributeParser:
    """
    Verify all three valid structures from the real dataset
    (05_GOLDEN_SAMPLE_20.json).
    """

    def test_fully_populated_attribute(self):
        """All three keys present — confirmed from rows 0, 3, 39, etc."""
        attr = DeliveryAttribute(label="Voltage Rating", value="120", uom="V")
        assert attr.label == "Voltage Rating"
        assert attr.value == "120"
        assert attr.uom == "V"
        assert attr.has_value is True
        assert attr.has_uom is True

    def test_value_present_uom_absent(self):
        """label + value only, no uom — confirmed from multiple rows."""
        attr = DeliveryAttribute(label="Material", value="Steel")
        assert attr.label == "Material"
        assert attr.value == "Steel"
        assert attr.uom is None
        assert attr.has_value is True
        assert attr.has_uom is False

    def test_label_only_no_value_no_uom(self):
        """Label-only — attribute exists in the schema but value is missing.
        Confirmed from: Model, Plug Type, Color, etc. in the real dataset."""
        attr = DeliveryAttribute(label="Model")
        assert attr.label == "Model"
        assert attr.value is None
        assert attr.uom is None
        assert attr.has_value is False
        assert attr.has_uom is False

    def test_explicit_null_value(self):
        """An explicit null should also parse to None without error."""
        attr = DeliveryAttribute(label="Color", value=None)
        assert attr.value is None
        assert attr.has_value is False

    def test_explicit_null_uom(self):
        attr = DeliveryAttribute(label="R-Value", value="R6.5", uom=None)
        assert attr.value == "R6.5"
        assert attr.uom is None

    def test_parse_from_dict_full(self):
        """Confirm round-trip from dict (as produced by the AI pipeline)."""
        data = {"label": "Amperage Rating", "value": "15", "uom": "A"}
        attr = DeliveryAttribute.model_validate(data)
        assert attr.label == "Amperage Rating"
        assert attr.value == "15"
        assert attr.uom == "A"

    def test_parse_from_dict_label_only(self):
        data = {"label": "Phase"}
        attr = DeliveryAttribute.model_validate(data)
        assert attr.label == "Phase"
        assert attr.value is None
        assert attr.uom is None

    def test_parse_from_json_string(self):
        """Confirm parsing from raw JSON — as received from P2 pipeline."""
        raw = '{"label": "Depth With Door Open", "value": "50-1/4", "uom": "in"}'
        attr = DeliveryAttribute.model_validate(json.loads(raw))
        assert attr.label == "Depth With Door Open"
        assert attr.value == "50-1/4"
        assert attr.uom == "in"

    def test_missing_label_raises_validation_error(self):
        """label is required — absent label must raise ValidationError."""
        with pytest.raises(ValidationError):
            DeliveryAttribute(value="Steel")

    def test_label_required_field(self):
        """label is the primary key of a DeliveryAttribute."""
        with pytest.raises((ValidationError, TypeError)):
            DeliveryAttribute()

    # --- Distinction: missing value vs. empty value ---

    def test_empty_string_value_preserved(self):
        """Empty string is NOT the same as absent. Preserve it as-is."""
        attr = DeliveryAttribute(label="Color", value="")
        assert attr.value == ""
        # Note: has_value is True for empty string (the key exists)
        assert attr.has_value is True

    def test_none_vs_empty_distinction(self):
        """None (absent) and empty string must not be conflated."""
        absent = DeliveryAttribute(label="Color")
        empty = DeliveryAttribute(label="Color", value="")
        assert absent.value is None
        assert empty.value == ""
        assert absent.value != empty.value

    # --- Golden fixture round-trip ---

    def test_round_trip_with_fraction_value(self):
        """Fraction values from row 0 must survive parse round-trip unchanged."""
        data = {"label": "Depth With Door Open", "value": "50-1/4", "uom": "in"}
        attr = DeliveryAttribute.model_validate(data)
        assert attr.value == "50-1/4"  # must NOT be converted to 0.5 or 0.25

    def test_round_trip_with_deg_f_uom(self):
        """UOM with internal space ('deg F') must survive round-trip."""
        data = {"label": "Operating Temperature", "value": "-4 to 122", "uom": "deg F"}
        attr = DeliveryAttribute.model_validate(data)
        assert attr.uom == "deg F"

    def test_round_trip_with_compound_value(self):
        """Compound comma-separated value must survive round-trip unchanged."""
        data = {
            "label": "Charging Current",
            "value": "1.5 A, 2 A"
        }
        attr = DeliveryAttribute.model_validate(data)
        assert attr.value == "1.5 A, 2 A"


# ===========================================================================
# Schema constants
# ===========================================================================

class TestSchemaConstants:
    """Verify schema version and enumerations are intact."""

    def test_schema_version_is_0_1_0(self):
        assert SCHEMA_VERSION == "0.1.0"

    def test_attribute_status_has_all_required_values(self):
        expected = {
            "verified", "candidate", "missing",
            "conflicting", "unsupported", "needs_human_review",
        }
        actual = {s.value for s in AttributeStatus}
        assert expected == actual

    def test_validation_error_codes_include_key_codes(self):
        assert ValidationErrorCode.LOV_VIOLATION.value == "LOV_VIOLATION"
        assert ValidationErrorCode.CHAR_LIMIT_EXCEEDED.value == "CHAR_LIMIT_EXCEEDED"
        assert ValidationErrorCode.PLACEHOLDER_VALUE.value == "PLACEHOLDER_VALUE"
        assert ValidationErrorCode.UNIT_INVALID.value == "UNIT_INVALID"
        assert ValidationErrorCode.MISSING_REQUIRED.value == "MISSING_REQUIRED"
