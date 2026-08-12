# PRISM — Evaluation and Quality Gates

## Purpose

PRISM's core claim is trustworthiness. Therefore evaluation is a product feature, not merely a developer test.

## Metrics

### 1. Field-level accuracy

Compare predicted field values to the ground truth.

Use:
- exact match for fields requiring exact controlled values
- normalized comparison for fields where whitespace/case/format normalization is permitted

Do not use fuzzy matching blindly for fields where the value must come from an LOV.

### 2. Completeness

```text
completeness =
populated required fields / total required fields
```

### 3. Allowed-value compliance

```text
LOV compliance =
valid controlled values / controlled-value fields
```

### 4. Unit compliance

Check:
- approved abbreviation
- expected spacing
- correct normalized representation
- valid conversion where conversion is required

### 5. Character-limit compliance

For every constrained output field:
- compute actual length
- compare with rule limit
- report violations by field

### 6. Provenance coverage

```text
documentation coverage =
fields with acceptable evidence / fields requiring evidence
```

### 7. Conflict detection

Measure:
- known conflicts detected
- false conflict flags
- unresolved conflicts
- conflicts correctly routed to human review

### 8. Human-review rate

Track how often the system refuses to invent data and instead asks for review.

This is not automatically a bad metric. For uncertain cases, a controlled review state is preferable to hallucination.

## Quality gates

A candidate implementation should fail a quality gate when it:
- invents a controlled value not present in the approved vocabulary
- invents unsupported product facts
- violates mandatory character limits
- emits invalid units
- treats placeholders as real values
- claims verification without supporting evidence
- hides a known source conflict

## Regression test format

Each golden case should contain:

```json
{
  "case_id": "product_001",
  "input": {},
  "expected": {},
  "rules": [],
  "known_conflicts": [],
  "expected_review": false
}
```

## Test layers

### Unit tests
Pure deterministic functions:
- normalization
- placeholder handling
- unit validation
- character limits
- LOV checks
- score calculations

### Contract tests
Verify the Product Intelligence JSON shape.

### Golden tests
Run selected known products against expected results.

### Dataset evaluation
Run the evaluator across the 200 labelled rows and generate:
- aggregate metrics
- per-field metrics
- failure list
- worst-performing fields
- sample disagreements

## Evaluation output

A useful evaluator report should answer:
1. How accurate is the system?
2. Which fields fail most often?
3. Which failures are formatting vs factual?
4. How many values violate controlled vocabularies?
5. How much evidence is attached?
6. How many conflicts were detected?
7. How many uncertain cases were safely escalated?
8. Did quality improve after a code/model change?

## Golden principle

**Never optimize for a prettier JSON response at the expense of measurable correctness.**
