"""
PRISM — Metric Calculations
============================
Owner: P3
Phase: 0 skeleton — function signatures only. Logic implemented in Phase 3/5.

Metrics are deterministic computations over structured product data.
No LLM calls. No magic numbers. Weights come from configuration.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .schemas import ProductIntelligenceResponse, EvaluationMetrics


def compute_field_accuracy(
    expected: Dict[str, Optional[str]],
    actual: Dict[str, Optional[str]],
    normalized_fields: List[str] | None = None,
) -> float:
    """
    Compute the fraction of fields where actual matches expected.

    For fields in normalized_fields, apply normalized comparison.
    For all other fields, apply exact comparison.

    Args:
        expected: Dict of field_name → expected value.
        actual:   Dict of field_name → actual value produced by the pipeline.
        normalized_fields: Fields where normalized comparison is permitted.

    Returns:
        Accuracy score in [0.0, 1.0].
    """
    raise NotImplementedError("compute_field_accuracy: to be implemented in Phase 5")


def compute_lov_compliance(
    product: ProductIntelligenceResponse,
    lov_registry: Dict[str, List[str]],
) -> float:
    """
    Compute the fraction of LOV-constrained fields that have approved values.

    Formula: valid_lov_fields / total_lov_fields

    Args:
        product: The full ProductIntelligenceResponse.
        lov_registry: A mapping of field_name → list of approved values.

    Returns:
        LOV compliance score in [0.0, 1.0].
    """
    raise NotImplementedError("compute_lov_compliance: to be implemented in Phase 5")


def compute_unit_compliance(
    product: ProductIntelligenceResponse,
    approved_units: List[str],
) -> float:
    """
    Compute the fraction of unit-bearing fields that use approved abbreviations.

    Args:
        product: The full ProductIntelligenceResponse.
        approved_units: Approved unit abbreviations from the UOM standard.

    Returns:
        Unit compliance score in [0.0, 1.0].
    """
    raise NotImplementedError("compute_unit_compliance: to be implemented in Phase 5")


def compute_character_compliance(
    product: ProductIntelligenceResponse,
    char_limits: Dict[str, int],
) -> float:
    """
    Compute the fraction of character-limited fields that are within limits.

    Args:
        product: The full ProductIntelligenceResponse.
        char_limits: A mapping of field_name → character limit.
                     TODO: CONFIRM WITH TEAM — exact limits per field.

    Returns:
        Character compliance score in [0.0, 1.0].
    """
    raise NotImplementedError("compute_character_compliance: to be implemented in Phase 5")


def aggregate_evaluation_metrics(results: List[Dict[str, Any]]) -> EvaluationMetrics:
    """
    Aggregate per-case metrics across a batch of evaluation results.

    Args:
        results: List of per-case metric dicts.

    Returns:
        EvaluationMetrics with averaged/aggregated values.
    """
    raise NotImplementedError("aggregate_evaluation_metrics: to be implemented in Phase 5")
