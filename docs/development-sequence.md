# PRISM — Development Sequence

> **Purpose**: Define the dependency-safe order of work so parallel teams can move fast without blocking each other.

---

## Dependency rationale

The sequence is driven by three constraints:

1. **P3 contracts unblock both P1 and P2** — neither can build to an agreed response shape until P3 publishes the `ProductIntelligence` schema. This is why P3's schema work is the earliest Phase 1 deliverable.
2. **P2 needs a callable input before P1 integration** — P2 can develop against mock inputs/outputs independently of P1.
3. **End-to-end integration only requires all three skeletons to exist** — it does not require full features.

---

## Sequence

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 0  ·  Repository + Architecture + Ownership
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P3] Bootstrap monorepo structure                  ← THIS PHASE
  [P3] docs/team-ownership.md
  [P3] docs/integration-architecture.md
  [P3] contracts/README.md (contract identification)
  [P3] docs/development-sequence.md
  [ALL] Review and agree on boundaries

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 1  ·  Sub-project Skeletons  (parallel)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P1] Spring Boot skeleton
       - empty Spring Boot project (Maven or Gradle)
       - one health-check endpoint: GET /api/health → 200 OK
       - application.yml with port + placeholder AI service URL
       - pom.xml / build.gradle committed

  [P2] AI service skeleton
       - empty FastAPI (or Flask) project
       - one health-check endpoint: GET /health → 200 OK
       - requirements.txt committed
       - main.py / app.py skeleton

  [P3] Evaluation skeleton + contract schema        ← UNBLOCKS EVERYONE
       - ai-service/evaluation/ package created
       - Pydantic models: ProductIntelligence, QualityMetrics,
         ValidationResult, AttributeField, ProvenanceEntry, Conflict
       - contracts/product_intelligence.schema.json
       - contracts/mock/MOCK-001.json (synthetic example)
       - ai-service/evaluation/tests/ skeleton

  GATE: all three services have a runnable health-check
        P3 schema is published and reviewed by P1 + P2

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 2  ·  P2 Extraction Prototype
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P2] Implement extraction against mock/sample input
       - PDF / URL ingest
       - LLM extraction → raw candidate product dict
       - Gap detection
       - Map to P3's ProductCandidate schema

  [P3] Review P2 extraction output against contract   ← light review
       - check schema conformance
       - update schema if needed (versioned change)

  [P1] Stub the AI service HTTP call in backend
       - hardcoded to return the mock PI fixture from contracts/mock/

  GATE: P2 can produce a structured candidate from a real document

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 3  ·  P3 Ground Truth + Validators
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P3] Dataset profiler
       - analyze 200-item Input vs Delivery dataset
       - produce dataset_profile.json + profile_report.md

  [P3] Golden fixtures (5-10 initial cases)
       - hand-traced from ground-truth dataset
       - stored in evaluation/golden/

  [P3] Deterministic validators
       - is_placeholder()
       - normalize_whitespace(), normalize_unit()
       - validate_lov(), validate_character_limit()
       - compare_exact(), compare_normalized()
       - calculate_completeness()

  [P3] Unit tests for all validators

  GATE: validators pass tests; golden fixtures are committed

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 4  ·  P2 Enrichment + RAG
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P2] Research / RAG agent
       - web retrieval for missing fields
       - evidence attachment (source URL, snippet)
       - candidate enrichment

  [P2] Conflict surface
       - detect when two sources disagree on a field value
       - emit conflict records in the format P3 defines

  [P3] Review conflict format against contract        ← light review

  GATE: P2 can produce enriched candidates with evidence + conflicts

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 5  ·  P3 Evaluation + Product Health Score
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P3] Evaluator
       - evaluate(expected, actual) → EvaluationResult
       - field-level metrics
       - aggregate metrics

  [P3] Quality scorer
       - configurable weights (weights.yml)
       - calculate Product Health score
       - determine needs_human_review

  [P3] Contract validator
       - validate_product(ProductIntelligence) → ValidationResult

  [P3] Evaluation report generator

  [P3] Golden test suite (20-30 cases)

  GATE: evaluator runs against mock P2 output; produces readable report

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 6  ·  Integration
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P2 + P3] Wire P3 validators into the AI service pipeline
            - P2 calls validate_product() before returning response
            - P2 calls calculate_quality() before returning response

  [P1 + P2] Wire P1 backend → real AI service HTTP call
            - replace stub with actual endpoint
            - handle timeouts / error responses

  [P1] Store ProductIntelligence response in database
       - persist and expose via GET /api/products/{id}

  [ALL] End-to-end smoke test
        - upload a test document
        - receive PI response
        - verify quality metrics are populated

  GATE: full request round-trip works with real data

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PHASE 7  ·  End-to-End Demo Polish
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  [P1] Frontend integration + dashboard
  [P2] Extraction quality improvements
  [P3] Full 200-item evaluation run + report
  [ALL] Demo narrative rehearsal
  [ALL] Deployment to public URL

  GATE: demo works end-to-end from upload to intelligence report

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Why this order?

| Decision | Reason |
|----------|--------|
| P3 schema first in Phase 1 | Contracts unblock both P1 and P2 development |
| P2 extraction before P3 evaluation | Need real-ish output before evaluating it |
| P3 validators before P2 enrichment | P2 must call P3's interface during enrichment |
| Integration in Phase 6 | All three pieces must exist before wiring |
| Demo polish last | Only after integration is stable |

---

## Risk items

| Risk | Mitigation |
|------|-----------|
| P3 schema changes break P2 output | Version the schema; communicate changes in docs/ |
| P2 takes longer than expected | P3 can evaluate against synthetic mocks until P2 is ready |
| P1 integration blocks demo | Keep a demo mode that returns the mock fixture |
| Dataset columns differ from assumptions | Run dataset profiler first before finalizing validators |
