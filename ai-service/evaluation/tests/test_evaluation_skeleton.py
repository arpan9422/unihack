"""
PRISM — Evaluation Test Suite
==============================
Owner: P3
Phase: 0 skeleton

This test file establishes the testing framework structure.
Actual test implementations begin in Phase 3 (validators) and Phase 5 (evaluator).

Run with:
    cd ai-service
    pytest evaluation/tests/ -v
"""

import pytest


# ---------------------------------------------------------------------------
# Smoke test: confirm the package imports cleanly
# ---------------------------------------------------------------------------

def test_evaluation_package_imports():
    """Verify the evaluation package can be imported without errors."""
    from evaluation import schemas, validators, normalizers, metrics, evaluator, quality_score
    assert schemas is not None
    assert validators is not None
    assert normalizers is not None
    assert metrics is not None
    assert evaluator is not None
    assert quality_score is not None


def test_schema_version_constant():
    """Verify the schema version constant is defined."""
    from evaluation.schemas import SCHEMA_VERSION
    assert SCHEMA_VERSION == "0.1.0"


def test_attribute_status_enum():
    """Verify all expected attribute statuses are defined."""
    from evaluation.schemas import AttributeStatus
    expected_statuses = {
        "verified", "candidate", "missing",
        "conflicting", "unsupported", "needs_human_review"
    }
    actual_statuses = {s.value for s in AttributeStatus}
    assert expected_statuses == actual_statuses


def test_validation_error_codes_defined():
    """Verify key validation error codes are present."""
    from evaluation.schemas import ValidationErrorCode
    assert ValidationErrorCode.LOV_VIOLATION
    assert ValidationErrorCode.CHAR_LIMIT_EXCEEDED
    assert ValidationErrorCode.PLACEHOLDER_VALUE
    assert ValidationErrorCode.UNIT_INVALID
    assert ValidationErrorCode.MISSING_REQUIRED


# ---------------------------------------------------------------------------
# Placeholder test stubs — to be implemented in Phase 3
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Tests for now-implemented validators (moved to test_validators.py)
# These smoke-level versions remain here as a quick regression check.
# For the full test suite see test_validators.py.
# ---------------------------------------------------------------------------

def test_is_placeholder_known_values():
    """Smoke: is_placeholder returns True for all KNOWN_PLACEHOLDERS."""
    from evaluation.validators import is_placeholder, KNOWN_PLACEHOLDERS
    for placeholder in KNOWN_PLACEHOLDERS:
        assert is_placeholder(placeholder) is True


def test_is_placeholder_real_value():
    """Smoke: is_placeholder returns False for a real value."""
    from evaluation.validators import is_placeholder
    assert is_placeholder("Steel") is False


def test_normalize_whitespace():
    """Smoke: normalize_whitespace collapses internal spaces."""
    from evaluation.validators import normalize_whitespace
    assert normalize_whitespace("  Steel  Pipe  ") == "Steel Pipe"

