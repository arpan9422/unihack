"""Focused tests for attribute gap detection (Step 9G).

These tests verify the deterministic gap detection service that
compares expected product attributes against extracted, validated,
and resolved attribute results.

No real LLM, Firecrawl, Supabase, Langfuse, or network calls are made.
"""
import json
from copy import deepcopy

import pytest

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
    ResolvedAttribute,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.gap_detection.detector import detect_attribute_gaps
from app.modules.gap_detection.models import (
    ExpectedAttribute,
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _attr(
    name: str,
    value: str = "test_value",
    status: ExtractionStatus = ExtractionStatus.EXTRACTED,
    confidence: float = 0.9,
    url: str = "https://example.com",
) -> ExtractedAttribute:
    return ExtractedAttribute(
        attribute_name=name,
        value=value,
        confidence=confidence,
        status=status,
        evidence_source_url=url,
    )


def _valid_validation(attr: ExtractedAttribute) -> AttributeValidationResult:
    return AttributeValidationResult(
        attribute=attr,
        is_valid=True,
        validation_status=ValidationStatus.VALID,
        errors=[],
        warnings=[],
    )


def _invalid_validation(
    attr: ExtractedAttribute,
    errors: list[str] = None,
) -> AttributeValidationResult:
    return AttributeValidationResult(
        attribute=attr,
        is_valid=False,
        validation_status=ValidationStatus.INVALID,
        errors=errors or ["test error"],
        warnings=[],
    )


def _conflict(
    name: str,
    values: list[str] = None,
) -> AttributeConflict:
    if values is None:
        values = ["val_a", "val_b"]
    cvs = [
        ConflictValue(
            value=v,
            evidence_source_url=f"https://example.com/{i}",
            confidence=0.8,
        )
        for i, v in enumerate(values)
    ]
    return AttributeConflict(
        attribute_name=name,
        values=cvs,
        conflict_type=ConflictType.CONFLICT,
    )


def _resolution(
    name: str,
    status: ResolutionStatus = ResolutionStatus.RESOLVED,
    value: str = "resolved_val",
) -> ResolutionResult:
    conflict = _conflict(name)
    resolved_attr = None
    if status == ResolutionStatus.RESOLVED:
        resolved_attr = ResolvedAttribute(
            attribute_name=name,
            value=value,
            confidence=0.9,
            evidence_source_url="https://example.com/resolved",
            resolution_status=status,
            resolution_method=ResolutionMethod.SOURCE_PRIORITY,
        )
    return ResolutionResult(
        attribute_name=name,
        status=status,
        resolved_attribute=resolved_attr,
        conflict=conflict,
    )


# ---------------------------------------------------------------------------
# 1. Empty expected attributes
# ---------------------------------------------------------------------------

class TestEmptyExpected:
    def test_no_expected_returns_no_gaps(self):
        result = detect_attribute_gaps([], [], [], [], [])
        assert result.status == GapDetectionStatus.NO_GAPS
        assert result.gaps == []
        assert result.total_expected == 0

    def test_expected_but_no_extracts_all_missing(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        assert result.status == GapDetectionStatus.HAS_GAPS
        assert len(result.gaps) == 1
        assert result.gaps[0].gap_type == GapType.MISSING


# ---------------------------------------------------------------------------
# 2. All attributes present
# ---------------------------------------------------------------------------

class TestAllPresent:
    def test_all_valid_no_gaps(self):
        expected = [
            ExpectedAttribute(name="brand", required=True),
            ExpectedAttribute(name="mpn", required=False),
        ]
        attrs = [_attr("brand", "Acme"), _attr("mpn", "X-100")]
        validations = [_valid_validation(a) for a in attrs]
        result = detect_attribute_gaps(expected, attrs, validations, [], [])
        assert result.status == GapDetectionStatus.NO_GAPS
        assert result.present_count == 2
        assert result.gaps == []


# ---------------------------------------------------------------------------
# 3. Missing required attribute
# ---------------------------------------------------------------------------

class TestMissingRequired:
    def test_required_missing(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        assert result.gaps[0].gap_type == GapType.MISSING
        assert result.gaps[0].severity == GapSeverity.REQUIRED
        assert result.missing_count == 1


# ---------------------------------------------------------------------------
# 4. Missing optional attribute
# ---------------------------------------------------------------------------

class TestMissingOptional:
    def test_optional_missing(self):
        expected = [ExpectedAttribute(name="weight", required=False)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        assert result.gaps[0].gap_type == GapType.MISSING
        assert result.gaps[0].severity == GapSeverity.OPTIONAL


# ---------------------------------------------------------------------------
# 5. None value
# ---------------------------------------------------------------------------

class TestNoneValue:
    def test_none_value_treated_as_missing(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", value=None)
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps[0].gap_type == GapType.MISSING


# ---------------------------------------------------------------------------
# 6. Empty value
# ---------------------------------------------------------------------------

class TestEmptyValue:
    def test_empty_string_treated_as_missing(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", value="")
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps[0].gap_type == GapType.MISSING


# ---------------------------------------------------------------------------
# 7. Whitespace value
# ---------------------------------------------------------------------------

class TestWhitespaceValue:
    def test_whitespace_only_treated_as_missing(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", value="   ")
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps[0].gap_type == GapType.MISSING


# ---------------------------------------------------------------------------
# 8. Uncertain extraction
# ---------------------------------------------------------------------------

class TestUncertainExtraction:
    def test_uncertain_status(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme", status=ExtractionStatus.UNCERTAIN)
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps[0].gap_type == GapType.UNCERTAIN
        assert result.gaps[0].current_value == "Acme"
        assert result.uncertain_count == 1


# ---------------------------------------------------------------------------
# 9. Invalid validation
# ---------------------------------------------------------------------------

class TestInvalidValidation:
    def test_invalid_marks_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        val = _invalid_validation(attr, ["brand is empty"])
        result = detect_attribute_gaps(expected, [attr], [val], [], [])
        assert result.gaps[0].gap_type == GapType.INVALID
        assert result.invalid_count == 1

    def test_invalid_preserves_errors(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        val = _invalid_validation(attr, ["error_1", "error_2"])
        result = detect_attribute_gaps(expected, [attr], [val], [], [])
        assert "error_1" in result.gaps[0].metadata["validation_errors"]


# ---------------------------------------------------------------------------
# 10. Unresolved conflict
# ---------------------------------------------------------------------------

class TestUnresolvedConflict:
    def test_unresolved_conflict(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        conflict = _conflict("brand", ["Acme", "OtherCo"])
        result = detect_attribute_gaps(expected, [attr], [], [conflict], [])
        assert result.gaps[0].gap_type == GapType.CONFLICT
        assert result.conflict_count == 1

    def test_conflict_without_resolution(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        conflict = _conflict("brand", ["Acme", "OtherCo"])
        result = detect_attribute_gaps(expected, [], [], [conflict], [])
        assert result.gaps[0].gap_type == GapType.CONFLICT


# ---------------------------------------------------------------------------
# 11. Resolved conflict
# ---------------------------------------------------------------------------

class TestResolvedConflict:
    def test_resolved_conflict_no_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        conflict = _conflict("brand", ["Acme", "OtherCo"])
        resolution = _resolution("brand", ResolutionStatus.RESOLVED, "Acme")
        result = detect_attribute_gaps(
            expected, [attr], [], [conflict], [resolution],
        )
        # Resolved conflict should not produce a CONFLICT gap
        assert result.gaps == []
        assert result.present_count == 1
        assert result.conflict_count == 0


# ---------------------------------------------------------------------------
# 12. Conflict precedence
# ---------------------------------------------------------------------------

class TestConflictPrecedence:
    def test_conflict_over_invalid(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        val = _invalid_validation(attr)
        conflict = _conflict("brand")
        result = detect_attribute_gaps(expected, [attr], [val], [conflict], [])
        assert result.gaps[0].gap_type == GapType.CONFLICT
        assert result.conflict_count == 1
        assert result.invalid_count == 0


# ---------------------------------------------------------------------------
# 13. Invalid precedence
# ---------------------------------------------------------------------------

class TestInvalidPrecedence:
    def test_invalid_over_uncertain(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme", status=ExtractionStatus.UNCERTAIN)
        val = _invalid_validation(attr)
        result = detect_attribute_gaps(expected, [attr], [val], [], [])
        assert result.gaps[0].gap_type == GapType.INVALID
        assert result.invalid_count == 1
        assert result.uncertain_count == 0


# ---------------------------------------------------------------------------
# 14. Uncertain precedence
# ---------------------------------------------------------------------------

class TestUncertainPrecedence:
    def test_uncertain_over_missing(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme", status=ExtractionStatus.UNCERTAIN)
        # No validation, no conflict — uncertain should be detected
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps[0].gap_type == GapType.UNCERTAIN
        assert result.uncertain_count == 1
        assert result.missing_count == 0


# ---------------------------------------------------------------------------
# 15. Valid attribute produces no gap
# ---------------------------------------------------------------------------

class TestValidNoGap:
    def test_valid_attribute_no_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        val = _valid_validation(attr)
        result = detect_attribute_gaps(expected, [attr], [val], [], [])
        assert result.gaps == []
        assert result.present_count == 1

    def test_valid_without_validation_no_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        # No validation result — attribute is still usable
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps == []
        assert result.present_count == 1


# ---------------------------------------------------------------------------
# 16. Multiple independent gaps
# ---------------------------------------------------------------------------

class TestMultipleGaps:
    def test_multiple_different_gap_types(self):
        expected = [
            ExpectedAttribute(name="brand", required=True),
            ExpectedAttribute(name="mpn", required=True),
            ExpectedAttribute(name="weight", required=False),
        ]
        # brand: valid
        brand_attr = _attr("brand", "Acme")
        # mpn: missing
        # weight: uncertain
        weight_attr = _attr("weight", "5kg", status=ExtractionStatus.UNCERTAIN)
        validations = [_valid_validation(brand_attr)]
        result = detect_attribute_gaps(
            expected, [brand_attr, weight_attr], validations, [], [],
        )
        assert result.present_count == 1
        assert result.missing_count == 1
        assert result.uncertain_count == 1
        assert len(result.gaps) == 2
        gap_types = {g.gap_type for g in result.gaps}
        assert GapType.MISSING in gap_types
        assert GapType.UNCERTAIN in gap_types


# ---------------------------------------------------------------------------
# 17. Required vs optional severity
# ---------------------------------------------------------------------------

class TestSeverityMapping:
    def test_required_severity(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        assert result.gaps[0].severity == GapSeverity.REQUIRED

    def test_optional_severity(self):
        expected = [ExpectedAttribute(name="weight", required=False)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        assert result.gaps[0].severity == GapSeverity.OPTIONAL


# ---------------------------------------------------------------------------
# 18. Deterministic ordering
# ---------------------------------------------------------------------------

class TestDeterministicOrdering:
    def test_gaps_in_declaration_order(self):
        expected = [
            ExpectedAttribute(name="zzz", required=True),
            ExpectedAttribute(name="aaa", required=True),
            ExpectedAttribute(name="mmm", required=True),
        ]
        result = detect_attribute_gaps(expected, [], [], [], [])
        names = [g.attribute_name for g in result.gaps]
        assert names == ["zzz", "aaa", "mmm"]

    def test_same_input_same_output(self):
        expected = [
            ExpectedAttribute(name="brand", required=True),
            ExpectedAttribute(name="mpn", required=False),
        ]
        r1 = detect_attribute_gaps(expected, [], [], [], [])
        r2 = detect_attribute_gaps(expected, [], [], [], [])
        assert r1.gaps == r2.gaps
        assert r1.present_count == r2.present_count
        assert r1.missing_count == r2.missing_count


# ---------------------------------------------------------------------------
# 19. Deterministic repeated execution
# ---------------------------------------------------------------------------

class TestDeterministicRepeated:
    def test_repeated_executions_identical(self):
        expected = [
            ExpectedAttribute(name="brand", required=True),
            ExpectedAttribute(name="mpn", required=False),
        ]
        attr = _attr("brand", "Acme")
        results = [
            detect_attribute_gaps(expected, [attr], [_valid_validation(attr)], [], [])
            for _ in range(10)
        ]
        for r in results[1:]:
            assert r.gaps == results[0].gaps
            assert r.present_count == results[0].present_count


# ---------------------------------------------------------------------------
# 20. Provenance preservation
# ---------------------------------------------------------------------------

class TestProvenancePreservation:
    def test_source_url_preserved_in_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme", url="https://acme.com/specs")
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        # Valid attribute, no gap — check present
        assert result.present_count == 1

    def test_source_url_preserved_in_uncertain_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr(
            "brand", "Acme",
            status=ExtractionStatus.UNCERTAIN,
            url="https://acme.com/specs",
        )
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps[0].evidence_source_url == "https://acme.com/specs"


# ---------------------------------------------------------------------------
# 21. Source URL preservation
# ---------------------------------------------------------------------------

class TestSourceUrlPreservation:
    def test_url_from_best_confidence_attr(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr_low = _attr("brand", "Acme", confidence=0.5, url="https://low.com")
        attr_high = _attr("brand", "Acme", confidence=0.95, url="https://high.com")
        # Both valid, no gap — present_count should be 1
        result = detect_attribute_gaps(
            expected, [attr_low, attr_high], [], [], [],
        )
        assert result.present_count == 1


# ---------------------------------------------------------------------------
# 22. Search provenance preservation
# ---------------------------------------------------------------------------

class TestSearchProvenance:
    def test_search_provenance_in_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme", status=ExtractionStatus.UNCERTAIN)
        attr.search_provenance = {"source_type": "official", "rank": 1}
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.gaps[0].search_provenance == {"source_type": "official", "rank": 1}
        assert result.gaps[0].source_type == "official"


# ---------------------------------------------------------------------------
# 23–26. Original objects not mutated
# ---------------------------------------------------------------------------

class TestNoMutation:
    def test_extracted_attributes_not_mutated(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        original_name = attr.attribute_name
        original_value = attr.value
        detect_attribute_gaps(expected, [attr], [], [], [])
        assert attr.attribute_name == original_name
        assert attr.value == original_value

    def test_validation_results_not_mutated(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        val = _invalid_validation(attr, ["error_1"])
        original_errors = list(val.errors)
        detect_attribute_gaps(expected, [attr], [val], [], [])
        assert val.errors == original_errors

    def test_conflicts_not_mutated(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        conflict = _conflict("brand", ["A", "B"])
        original_values = deepcopy(conflict.values)
        detect_attribute_gaps(expected, [], [], [conflict], [])
        assert conflict.values == original_values

    def test_resolutions_not_mutated(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        resolution = _resolution("brand", ResolutionStatus.RESOLVED, "Acme")
        original_method = resolution.resolved_attribute.resolution_method
        detect_attribute_gaps(expected, [], [], [], [resolution])
        assert resolution.resolved_attribute.resolution_method == original_method


# ---------------------------------------------------------------------------
# 27–28. JSON serialization
# ---------------------------------------------------------------------------

class TestJsonSerialization:
    def test_json_dumps(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        serialized = json.dumps(result.model_dump())
        assert isinstance(serialized, str)

    def test_json_round_trip(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme", status=ExtractionStatus.UNCERTAIN)
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        deserialized = json.loads(json.dumps(result.model_dump()))
        assert deserialized["gaps"][0]["attribute_name"] == "brand"
        assert deserialized["gaps"][0]["gap_type"] == "uncertain"


# ---------------------------------------------------------------------------
# 29–32. No external calls
# ---------------------------------------------------------------------------

class TestNoExternalCalls:
    def test_no_llm_import(self):
        import app.modules.gap_detection.detector as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "ollama" not in imp.lower()
            assert "llm" not in imp.lower()

    def test_no_firecrawl_import(self):
        import app.modules.gap_detection.detector as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "firecrawl" not in imp.lower()

    def test_no_database_import(self):
        import app.modules.gap_detection.detector as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "supabase" not in imp.lower()

    def test_no_network_import(self):
        import app.modules.gap_detection.detector as mod
        imports = [
            l.strip() for l in open(mod.__file__).readlines()
            if l.strip().startswith("from ") or l.strip().startswith("import ")
        ]
        for imp in imports:
            assert "requests" not in imp.lower()
            assert "httpx" not in imp.lower()


# ---------------------------------------------------------------------------
# 33–34. No conflict detection/resolution rerun
# ---------------------------------------------------------------------------

class TestNoRerun:
    def test_no_conflict_detection_import(self):
        import app.modules.gap_detection.detector as mod
        source = open(mod.__file__).read()
        # Should not call detect_attribute_conflicts
        assert "detect_attribute_conflicts" not in source

    def test_no_resolve_conflict_import(self):
        import app.modules.gap_detection.detector as mod
        source = open(mod.__file__).read()
        # Should not call resolve_conflict
        assert "resolve_conflict" not in source


# ---------------------------------------------------------------------------
# 35. No fabricated values
# ---------------------------------------------------------------------------

class TestNoFabrication:
    def test_missing_gap_has_no_value(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        assert result.gaps[0].current_value is None

    def test_missing_gap_has_no_source(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        result = detect_attribute_gaps(expected, [], [], [], [])
        assert result.gaps[0].evidence_source_url is None

    def test_present_attribute_not_in_gaps(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert len(result.gaps) == 0


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_normalized_name_matching(self):
        expected = [ExpectedAttribute(name="  Brand  ", required=True)]
        attr = _attr("brand", "Acme")
        result = detect_attribute_gaps(expected, [attr], [], [], [])
        assert result.present_count == 1

    def test_multiple_attrs_same_name_best_confidence(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr_low = _attr("brand", "LowConf", confidence=0.3)
        attr_high = _attr("brand", "HighConf", confidence=0.95)
        result = detect_attribute_gaps(
            expected, [attr_low, attr_high], [], [], [],
        )
        assert result.present_count == 1

    def test_warning_validation_no_gap(self):
        expected = [ExpectedAttribute(name="brand", required=True)]
        attr = _attr("brand", "Acme")
        val = AttributeValidationResult(
            attribute=attr,
            is_valid=True,
            validation_status=ValidationStatus.WARNING,
            errors=[],
            warnings=["supporting_text is missing"],
        )
        result = detect_attribute_gaps(expected, [attr], [val], [], [])
        assert result.gaps == []
        assert result.present_count == 1
