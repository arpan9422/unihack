# PRISM — Shared Contracts

> **Owner**: P3 (defines and publishes)  
> **Consumers**: P1 (Spring Boot backend), P2 (AI service extraction/enrichment pipeline)  
> **Rule**: No contract version bump without team review.

---

## Purpose

This directory contains the machine-readable contracts (JSON Schema) and human-readable documentation for the data shapes exchanged between PRISM's three services.

Contracts ensure that P1, P2, and P3 can develop independently and integrate without surprises.

---

## Contract inventory

### 1. `InputProductRequest`

**Direction**: Frontend → Spring Boot → AI Service  
**File**: `contracts/input_product_request.schema.json` *(to be created in Phase 1)*  

| Field | Type | Description | Status |
|-------|------|-------------|--------|
| `request_id` | string (UUID) | Unique trace ID | TODO: CONFIRM WITH TEAM |
| `input_type` | enum: `pdf`, `url`, `text` | Source type | TODO: CONFIRM WITH TEAM |
| `content` | string | Raw text OR base64 OR URL | TODO: CONFIRM WITH TEAM |
| `metadata` | object | Optional user/session info | TODO: CONFIRM WITH TEAM |

---

### 2. `ProductCandidate`

**Direction**: P2 extraction/enrichment → P3 validation  
**File**: `contracts/product_candidate.schema.json` *(to be created in Phase 1)*  

A raw extracted product before validation and quality scoring.

| Field | Type | Description | Status |
|-------|------|-------------|--------|
| `product_id` | string | Internal processing ID | TODO: CONFIRM WITH TEAM |
| `mpn` | string | Manufacturer part number | From ground-truth dataset |
| `brand` | string | Brand name (may be placeholder) | From ground-truth dataset |
| `manufacturer` | string | Manufacturer name | From ground-truth dataset |
| `title` | string | Product title | From ground-truth dataset |
| `short_description` | string | Short desc (character-limited) | TODO: CONFIRM char limit |
| `long_description` | string | Long desc | TODO: CONFIRM char limit |
| `category` | object | Category/class/department | TODO: CONFIRM WITH TEAM |
| `attributes` | object | Key → AttributeCandidate | From ground-truth dataset |

`AttributeCandidate` shape (per field):

| Field | Type | Description | Status |
|-------|------|-------------|--------|
| `value` | string \| null | Raw extracted value | Required |
| `normalized_value` | string \| null | After normalization | Optional at candidate stage |
| `confidence` | float [0.0–1.0] | Extraction confidence | Required |
| `sources` | array of Source | Evidence records | Required |
| `stage` | enum | `extracted`, `enriched`, `researched` | TODO: CONFIRM WITH TEAM |

---

### 3. `ValidationResult`

**Direction**: P3 validators → P2 pipeline (internal) / P1 response  
**File**: `contracts/validation_result.schema.json` *(to be created in Phase 1)*  

| Field | Type | Description | Status |
|-------|------|-------------|--------|
| `status` | enum | `valid`, `invalid`, `needs_review` | P3 defines |
| `errors` | array of ValidationError | Hard failures | P3 defines |
| `warnings` | array of ValidationWarning | Soft issues | P3 defines |

`ValidationError` shape:

| Field | Type | Description |
|-------|------|-------------|
| `field` | string | Which field failed |
| `code` | string | Error code (e.g. `LOV_VIOLATION`, `CHAR_LIMIT`) |
| `expected` | string \| null | Expected value or constraint |
| `actual` | string \| null | Actual value |
| `message` | string | Human-readable explanation |

---

### 4. `QualityMetrics`

**Direction**: P3 quality scorer → embedded in `ProductIntelligenceResponse`  
**File**: embedded in `product_intelligence.schema.json`  

| Metric | Formula | Status |
|--------|---------|--------|
| `completeness` | required fields populated / total required fields | P3 implements |
| `verification` | verified fields / total non-missing fields | P3 implements |
| `conflict` | clean fields / total fields (inverse of conflict rate) | P3 implements |
| `documentation_coverage` | fields with evidence / fields requiring evidence | P3 implements |
| `commerce_readiness` | TODO: CONFIRM WITH TEAM — based on which fields? | TODO |
| `overall_product_health` | weighted average of above (weights in config) | P3 implements |
| `needs_human_review` | bool — triggered by quality gates | P3 implements |

**Weights**: configurable in `ai-service/evaluation/config/weights.yml` (to be created in Phase 3)

---

### 5. `ProductIntelligenceResponse`

**Direction**: AI Service → Spring Boot → Frontend  
**File**: `contracts/product_intelligence.schema.json` *(skeleton created in Phase 0)*  

The master output contract. Defined by P3. Populated by P2. Consumed by P1.

Top-level shape:

```json
{
  "request_id": "...",
  "schema_version": "0.1.0",
  "product": { ... },
  "quality": { ... },
  "provenance": [ ... ],
  "conflicts": [ ... ],
  "validation": { ... }
}
```

See `contracts/product_intelligence.schema.json` for the full skeleton.

---

### 6. `EvaluationResult`

**Direction**: P3 evaluator → developer reports / CI  
**File**: `contracts/evaluation_result.schema.json` *(to be created in Phase 3)*  

Internal to P3. Used for regression testing and quality tracking.

| Field | Type | Description |
|-------|------|-------------|
| `case_id` | string | Golden test case ID |
| `metrics` | object | Field accuracy, completeness, LOV compliance, etc. |
| `failures` | array | Fields that failed expectations |
| `needs_human_review` | bool | Whether the case should escalate |
| `overall_pass` | bool | Whether quality gates passed |

---

## Versioning policy

- All contracts are versioned with a `schema_version` field (SemVer string).
- **PATCH** bump: backward-compatible additions (new optional field).
- **MINOR** bump: new required fields that have a default / are nullable.
- **MAJOR** bump: breaking changes — requires team review and coordination.
- Current version: **0.1.0** (bootstrap — nothing finalized)

---

## Mock data

The `contracts/mock/` directory contains **synthetic fixtures only**.

> ⚠️ **MOCK DATA — NOT GROUND TRUTH**  
> These fixtures do not represent real Unilog data.  
> They exist only for development bootstrapping.

Real ground-truth fixtures live in `ai-service/evaluation/golden/` and are derived from the actual 200-item dataset.
