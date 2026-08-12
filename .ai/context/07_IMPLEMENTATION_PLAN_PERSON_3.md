# Person 3 — Implementation Plan

## Objective

Build the independent **evaluation + data quality + product intelligence contract layer** first, then integrate it with the AI pipeline.

## Phase 1 — Repository/context setup

Create a dedicated area such as:

```text
prism/
  ai-service/
    ...
    evaluation/
      __init__.py
      schemas.py
      normalizers.py
      validators.py
      metrics.py
      evaluator.py
      quality_score.py
      golden/
      reports/
      tests/
```

Exact placement should follow the actual repository structure once initialized.

## Phase 2 — Dataset profiler

Build a script that:
- loads the 200-item Input and Delivery sheets
- reports sheet names and dimensions
- identifies columns
- detects missingness
- identifies placeholder values
- detects numeric/unit-bearing columns
- summarizes distinct values
- identifies likely controlled-vocabulary fields

Output:
- machine-readable profile JSON
- human-readable Markdown report

## Phase 3 — Golden dataset

Select representative products.

Start with 5–10 cases.

Then expand to 20–30.

Each case should explicitly document:
- source input
- expected output
- normalization rules
- fields that may remain missing
- conflict conditions
- review expectations

## Phase 4 — Deterministic validators

Implement independent functions for:

```text
is_placeholder(value)
normalize_whitespace(value)
normalize_unit(value)
validate_unit(value)
validate_lov(value, allowed_values)
validate_character_limit(value, limit)
compare_exact(expected, actual)
compare_normalized(expected, actual)
calculate_completeness(...)
calculate_provenance_coverage(...)
```

These should be easy to unit-test and should not depend on an LLM.

## Phase 5 — Evaluator

Implement:

```text
evaluate(expected_product, actual_product)
```

Return:
- field-level results
- errors
- warnings
- metrics
- overall status

Example conceptual result:

```json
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
  "needs_human_review": false
}
```

## Phase 6 — Product Health score

Implement a configurable scoring function.

Do not hard-code an unexplained formula.

Example configuration concept:

```yaml
weights:
  completeness: 0.20
  verification: 0.25
  conflict: 0.20
  documentation_coverage: 0.15
  commerce_readiness: 0.20
```

The actual weights are a team decision and should be version-controlled.

## Phase 7 — Contract validation

Define Pydantic models for:
- Product
- AttributeEvidence
- Provenance
- Conflict
- QualityMetrics
- ValidationResult
- ProductIntelligence

Use strict validation for the fields that must obey controlled vocabularies and structural constraints.

## Phase 8 — Integration

Expose a small internal interface such as:

```text
validate_product(product_intelligence)
evaluate_product(expected, actual)
calculate_quality(product_intelligence)
```

The rest of the AI system should be able to call these without knowing evaluator internals.

## Phase 9 — Reporting

Generate a developer-facing report:

```text
Evaluation Summary
------------------
Overall accuracy:
Completeness:
LOV compliance:
Unit compliance:
Character compliance:
Provenance coverage:
Conflict detection:
Human-review rate:

Top failing fields:
1.
2.
3.

Worst examples:
...
```

## Phase 10 — CI regression

Once the repository has CI:
- run unit tests
- run contract tests
- run golden tests
- fail the build if critical quality regressions occur

## Priority order for the 7–8 day hackathon

P0:
- dataset understanding
- golden cases
- validators
- evaluator
- Product Intelligence schema

P1:
- quality scoring
- report generation
- AI-service integration
- contract tests

P2:
- full 200-row evaluation
- CI regression
- richer conflict analysis

Do not spend time polishing frontend features in this scope.
