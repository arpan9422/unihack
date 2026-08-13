# PRISM Spring Boot ↔ AI Backend Contract

## Purpose

This document defines the stable boundary between Spring Boot and the
Python/LangGraph AI backend.

## Ownership

Spring Boot owns: - authenticated identity -
organization/project/product identity - job lifecycle - job events -
persistence - REST APIs - SSE - attributes/evidence/conflicts -
reports/exports

AI backend owns: - LangGraph orchestration - manufacturer discovery -
web research - document acquisition - PDF/OCR parsing - LLM extraction -
gap detection - enrichment - RAG - validation reasoning - conflict
candidate generation - knowledge graph operations

## Start a job

``` http
POST /internal/ai/jobs
```

``` json
{
  "jobId": "uuid",
  "productId": "uuid",
  "projectId": "uuid",
  "jobType": "FULL_ENRICHMENT",
  "input": {
    "productName": "...",
    "brand": null,
    "manufacturer": "...",
    "modelNumber": "...",
    "category": "...",
    "description": "..."
  }
}
```

The AI service should acknowledge quickly and continue processing
asynchronously.

## Progress event

``` http
POST /internal/jobs/{jobId}/events
```

``` json
{
  "eventType": "ATTRIBUTE_EXTRACTED",
  "stage": "EXTRACTION",
  "progress": 55,
  "message": "Extracted 17 attributes",
  "payload": {
    "attributeCount": 17
  }
}
```

Spring: 1. authenticates the callback 2. validates the job 3. saves
JobEvent 4. updates Job progress/current stage 5. publishes SSE

## Final result

``` http
POST /internal/jobs/{jobId}/result
```

Conceptual response:

``` json
{
  "status": "COMPLETED_WITH_CONFLICTS",
  "identity": {
    "brand": "Example Brand",
    "manufacturer": "Example Manufacturer",
    "modelNumber": "ABC-123"
  },
  "attributes": [
    {
      "attributeName": "Voltage",
      "normalizedName": "voltage",
      "valueText": "120 V",
      "valueNumber": 120,
      "valueUnit": "V",
      "status": "VALID",
      "confidence": 0.97,
      "validationStatus": "PASSED",
      "evidence": [
        {
          "sourceUrl": "https://manufacturer.example/product",
          "snippet": "Rated voltage: 120 V",
          "extractionMethod": "WEB_EXTRACTION",
          "confidence": 0.98
        }
      ]
    }
  ],
  "missingFields": ["Warranty"],
  "conflicts": [],
  "resultSummary": {
    "attributesFound": 17,
    "verifiedAttributes": 15,
    "missingAttributes": 1,
    "conflicts": 0,
    "overallConfidence": 0.93
  }
}
```

## Failure

``` http
POST /internal/jobs/{jobId}/failed
```

``` json
{
  "errorCode": "SOURCE_DISCOVERY_FAILED",
  "errorMessage": "No authoritative manufacturer source was found",
  "retryable": true
}
```

Spring updates the job to the appropriate state.

## Idempotency

AI callbacks may be retried.

Spring must prevent duplicate creation where possible.

Use stable IDs, content hashes and/or deterministic lookup keys for: -
sources - documents - attributes - evidence - conflict candidates

Job events should also tolerate duplicate delivery.

## Unknown values

If evidence is unavailable:

``` json
{
  "attributeName": "Warranty",
  "status": "MISSING",
  "confidence": null
}
```

Do not invent a value.

## Provenance

Externally researched attributes should include: - source URL -
source/document identifier when available - snippet/source span - page
number when applicable - extraction method - confidence

## Conflict preservation

If two credible sources disagree, return all candidates.

Spring must preserve: - conflict - candidates - evidence - status -
resolution method - resolution reason

## Service authentication

Internal callbacks must be authenticated with a server-side secret or
signed service token.

The secret must never reach the frontend.

## Stable pipeline stages

Use application-facing stages:

``` text
SOURCE_DISCOVERY
WEB_INTERACTION
EVIDENCE_ACQUISITION
DOCUMENT_PARSING
EXTRACTION
GAP_DETECTION
ENRICHMENT
VALIDATION
CONFLICT_DETECTION
RESOLUTION
KNOWLEDGE_GRAPH
REPORT_GENERATION
```

The Python implementation may contain more granular internal stages, but
it should map them to this stable contract.

## Architectural rule

Spring Boot is the application system of record.

Python/LangGraph is the intelligence engine.

The interface should be asynchronous, authenticated, versionable and
based on stable business concepts.
