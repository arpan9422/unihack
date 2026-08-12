"""
PRISM — Evaluation Package
==========================
Owner: P3

This package provides:
- Pydantic schema models (schemas.py)
- Deterministic validator functions (validators.py)
- Value normalizers (normalizers.py)
- Metric calculations (metrics.py)
- evaluate(expected, actual) function (evaluator.py)
- Product Health scoring (quality_score.py)

The package is designed to be callable from:
1. The P2 pipeline (internal Python import)
2. Standalone scripts / CI regression tests
3. A future HTTP endpoint if team decides to expose it

Nothing in this package should require a live LLM call.
All logic must be deterministic and testable.
"""
