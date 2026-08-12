"""
PRISM — Evaluator
==================
Owner: P3
Phase: 0 skeleton — function signature only. Logic implemented in Phase 5.

The evaluator compares system output against ground truth golden cases.
It is callable from:
1. pytest golden tests
2. CI regression pipeline
3. Developer scripts for manual inspection

evaluate() must be independently runnable — it must NOT require a running
AI service, Spring Boot backend, or frontend.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from .schemas import EvaluationResult, EvaluationMetrics


def evaluate(
    expected: Dict[str, Any],
    actual: Dict[str, Any],
    case_id: str = "unknown",
) -> EvaluationResult:
    """
    Compare a system-produced product response against a ground-truth golden case.

    Args:
        expected: Ground-truth dict (from a golden fixture in evaluation/golden/).
                  Shape follows the golden case format defined in 06_EVALUATION_AND_QUALITY_GATES.md.
        actual:   The ProductIntelligenceResponse dict produced by the AI pipeline.
        case_id:  Identifier for the golden test case (e.g. "product_001").

    Returns:
        EvaluationResult containing:
        - metrics: field-level and aggregate scores
        - failures: list of fields/assertions that failed
        - needs_human_review: bool
        - overall_pass: bool (True if all quality gates pass)

    Raises:
        ValueError: If expected or actual are missing required fields.

    Example conceptual result (from 07_IMPLEMENTATION_PLAN_PERSON_3.md):
        {
            "case_id": "product_001",
            "metrics": {
                "field_accuracy": 0.91,
                "completeness": 0.95,
                "lov_compliance": 1.0,
                "unit_compliance": 0.96,
                "character_compliance": 0.92,
                "provenance_coverage": 0.88
            },
            "failures": [],
            "needs_human_review": false,
            "overall_pass": true
        }
    """
    raise NotImplementedError("evaluate: to be implemented in Phase 5")
