# PRISM — Product Intelligence Contract

## Goal

Define one stable, machine-readable representation of the final product intelligence result.

The contract must support:
- product fields
- normalized values
- confidence
- provenance
- conflicts
- validation status
- quality metrics
- human-review decisions

## Design principle

Do not mix internal evaluator metadata into the core product attribute value.

A product attribute should conceptually look like:

```json
{
  "value": "Professional Series",
  "normalized_value": "Professional Series",
  "confidence": 0.94,
  "status": "verified",
  "sources": [
    {
      "type": "manufacturer_document",
      "url": "https://example.com/source",
      "evidence": "..."
    }
  ],
  "conflicts": [],
  "reason": "Matched manufacturer documentation."
}
```

## Suggested top-level shape

```json
{
  "product": {
    "mpn": "",
    "brand": "",
    "manufacturer": "",
    "title": "",
    "short_description": "",
    "long_description": "",
    "category": {},
    "attributes": {}
  },
  "quality": {
    "completeness": 0.0,
    "verification": 0.0,
    "conflict": 0.0,
    "documentation_coverage": 0.0,
    "commerce_readiness": 0.0,
    "overall_product_health": 0.0,
    "needs_human_review": false
  },
  "provenance": [],
  "conflicts": [],
  "validation": {
    "status": "pending",
    "errors": [],
    "warnings": []
  }
}
```

This is a working engineering proposal, not a claim that the official Unilog schema has exactly this shape. The final contract must be reconciled against the actual delivery columns and team API decisions.

## Attribute status

Recommended conceptual states:
- `verified`
- `candidate`
- `missing`
- `conflicting`
- `unsupported`
- `needs_human_review`

## Confidence

Confidence should be evidence-aware.

Avoid:
- arbitrary confidence values
- confidence based only on LLM wording
- 1.0 confidence when evidence is absent

Confidence should be derived from measurable signals where practical:
- source authority
- exact/normalized match
- rule validation
- cross-source agreement
- contradiction
- completeness of evidence

## Provenance

Every important generated or enriched field should be traceable to evidence.

At minimum capture:
- source type
- source locator/URL when available
- evidence snippet or reference
- extraction/enrichment stage
- timestamp if the application requires it

## Conflicts

A conflict should identify:
- field
- competing values
- sources supporting each value
- conflict type
- selected value, if any
- selection reason
- whether human review is required

## Quality result

The quality layer should be deterministic wherever possible.

For example:
- completeness = required fields populated / required fields
- allowed-value compliance = valid controlled values / controlled-value fields
- character compliance = fields within limits / constrained fields
- provenance coverage = supported fields with evidence / fields requiring evidence

The exact weighting of Product Health should be configurable and documented rather than hidden.
