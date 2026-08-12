# Team Ownership — Person 3

## Why this file exists

The team has multiple people working in parallel. Person 3 must have a clearly separate implementation area and must not accidentally rebuild another teammate's work.

## Person 3 ownership

Person 3 owns the **data intelligence quality/evaluation layer and contracts**.

### Primary deliverables

1. Dataset profiler
   - inspect raw columns
   - identify field types
   - missingness
   - placeholder values
   - controlled-vocabulary fields
   - unit-bearing fields
   - expected output fields

2. Ground-truth regression suite
   - select representative products from the 200-item labelled dataset
   - create deterministic expected cases
   - include normal, missing, placeholder, normalization and conflict cases

3. Evaluator
   - compare system output against ground truth
   - field-level exact accuracy where appropriate
   - normalized accuracy where appropriate
   - completeness
   - allowed-value compliance
   - unit compliance
   - character-limit compliance
   - provenance/source coverage
   - conflict detection quality

4. Golden records
   - maintain a small set of canonical examples
   - use them as regression tests during development

5. Product Intelligence contract
   - define the stable JSON shape exchanged between AI processing, validation, main backend and frontend
   - keep evaluation metadata separate from user-facing product fields where possible

6. Quality gates
   - define pass/fail thresholds
   - flag `needs_human_review`
   - prevent unsupported values from being silently accepted

7. Integration contract
   - document what the AI service must send
   - document what the main backend can expect
   - provide example request/response payloads

## Explicitly out of scope

Do NOT take ownership of:
- Next.js UI
- Spring Boot upload handling
- Spring Boot database CRUD
- general authentication
- main backend infrastructure
- document ingestion implementation owned by another teammate
- LLM extraction implementation
- web research/RAG implementation
- generic vector database setup unless needed specifically to support the evaluation contract

## Definition of done

Person 3 is done when:
- a developer can run an evaluator against generated product JSON;
- the evaluator produces field-level and aggregate metrics;
- representative golden cases are version-controlled;
- invalid/unsupported values are detected;
- the Product Intelligence JSON contract is documented and validated;
- the quality result can be consumed by the rest of the application;
- a small end-to-end test can prove that the pipeline improves or degrades in measurable terms.
