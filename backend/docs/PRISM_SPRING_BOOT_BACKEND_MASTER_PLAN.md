# PRISM Spring Boot Backend --- Master Plan

## 1. Purpose

PRISM (Product Research & Intelligence System) is the
application/control-plane backend for the UniHack AI-powered product
intelligence platform.

The Spring Boot backend sits between the frontend and the
Python/LangGraph AI backend.

``` text
Next.js / React
      |
 REST + SSE
      v
Spring Boot
      |
 Internal REST
      v
Python AI / LangGraph
      |
      +-- web research
      +-- web research (SearXNG/Crawl4AI)
      +-- PDF/OCR
      +-- LLM extraction
      +-- RAG
      +-- validation
      +-- conflict reasoning
      +-- Neo4j / vector store
```

Spring Boot is NOT the AI reasoning engine.

## 2. Core principle

Never invent unsupported product information.

The platform should prefer: - verified manufacturer information -
field-level provenance - explicit uncertainty - conflict preservation -
graceful missing values

The UniHack Solution Guide says the output is constrained rather than
creative, manufacturer sources are preferred, placeholders are not data,
and depth is more valuable than shallow automation of every stage.

## 3. Spring Boot responsibilities

Spring Boot owns: - authentication integration - organization/tenant
access - projects - products - CSV ingestion - jobs - job events - SSE -
sources - document metadata - product attributes - evidence -
conflicts - reports - exports - AI-backend communication - PostgreSQL
persistence - API validation/error handling

The AI backend owns: - source discovery - web interaction - evidence
acquisition - document parsing/OCR - LLM/NLP extraction - gap
detection - manufacturer research - RAG - AI validation - conflict
candidate generation - knowledge graph operations

## 4. Domain lifecycle

``` text
Organization
   |
Project
   |
Product
   +-- Jobs
   |    +-- Job Events
   |
   +-- Sources
   |    +-- Documents
   |
   +-- Product Attributes
   |    +-- Attribute Evidence
   |
   +-- Conflicts
   |    +-- Conflict Candidates
   |
   +-- Reports
```

A product is permanent business identity. A job represents one
processing execution. A product may have multiple jobs over time.

## 5. Database

Use PostgreSQL through Supabase.

Tables: - users - organizations - organization_members - projects -
products - jobs - job_events - sources - documents -
product_attributes - attribute_evidence - conflicts -
conflict_candidates - reports

Large/raw files belong in S3/object storage. PostgreSQL stores metadata,
workflow state, structured intelligence and provenance.

## 6. Canonical product intelligence

Do NOT make the 252-column delivery CSV the internal model.

Use a canonical model:

``` json
{
  "identity": {},
  "classification": {},
  "attributes": [],
  "features": [],
  "descriptions": {},
  "sources": [],
  "evidence": [],
  "conflicts": [],
  "missingFields": [],
  "overallConfidence": 0.0
}
```

The delivery CSV is an export generated from this model.

## 7. Dynamic attributes

Attributes are category dependent.

Do not add fixed Product fields such as `voltage`, `weight`, `color`,
etc.

Use ProductAttribute: - attributeName - normalizedName - valueText -
valueNumber - valueUnit - valueJson - status - confidence -
validationStatus

This allows different product categories to have different attribute
sets without changing the database schema.

## 8. Evidence

Important extracted attributes should point to evidence.

Example:

``` text
Voltage = 120 V
  |
  +-- manufacturer URL
  +-- specification PDF
  +-- page number
  +-- source snippet
  +-- extraction method
  +-- confidence
```

Evidence is a core PRISM differentiator.

## 9. Conflict handling

Never silently overwrite disagreement.

Example:

``` text
Manufacturer website -> 4 kg
Technical manual      -> 2 kg
```

Store: - conflict - candidate values - evidence for each candidate -
resolution state - resolution method - resolution reason

Conflict types: - VALUE_MISMATCH - UNIT_MISMATCH - VARIANT_MISMATCH -
SOURCE_DISAGREEMENT - OUTDATED_SOURCE

Conflict states: - OPEN - UNDER_REVIEW - RESOLVED - DISMISSED

A job can finish as `COMPLETED_WITH_CONFLICTS`.

## 10. Job architecture

Enrichment is asynchronous.

``` text
POST /api/products/{productId}/jobs
        |
        v
create Job
        |
        v
QUEUED
        |
        v
call AI backend
        |
        v
AI pipeline
```

The request returns a job ID immediately.

Frontend then uses:

``` text
GET /api/jobs/{jobId}
GET /api/jobs/{jobId}/stream
```

## 11. AI communication

Spring calls an internal AI endpoint:

``` http
POST /internal/ai/jobs
```

Example request:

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

The AI backend should acknowledge quickly and process asynchronously.

It sends events back:

``` http
POST /internal/jobs/{jobId}/events
```

and the final result:

``` http
POST /internal/jobs/{jobId}/result
```

or failure:

``` http
POST /internal/jobs/{jobId}/failed
```

## 12. Event flow

``` text
AI Backend
   |
   v
Spring callback
   |
   +-- persist job_event
   +-- update jobs.progress/current_stage
   +-- publish SSE
   |
   v
Frontend
```

Typical events: - JOB_STARTED - SOURCE_DISCOVERED -
DOCUMENT_DISCOVERED - DOCUMENT_PARSED - ATTRIBUTES_EXTRACTED -
GAP_DETECTED - ENRICHMENT_COMPLETED - VALIDATION_COMPLETED -
CONFLICT_DETECTED - JOB_COMPLETED - JOB_FAILED

## 13. Product intelligence endpoint

The main product-detail API should be:

``` http
GET /api/products/{productId}/intelligence
```

It should aggregate: - identity - classification - attributes -
evidence - sources - conflicts - missing fields - latest job -
confidence - reports

The frontend should not need to understand the PostgreSQL table
structure.

## 14. Recommended API

### Projects/products

``` text
GET    /api/organizations/{orgId}/projects
POST   /api/organizations/{orgId}/projects
GET    /api/projects/{projectId}
PATCH  /api/projects/{projectId}

POST   /api/projects/{projectId}/products
POST   /api/projects/{projectId}/products/import
GET    /api/projects/{projectId}/products
GET    /api/products/{productId}
PATCH  /api/products/{productId}
DELETE /api/products/{productId}
GET    /api/products/{productId}/intelligence
```

### Jobs

``` text
POST /api/products/{productId}/jobs
GET  /api/jobs/{jobId}
GET  /api/jobs/{jobId}/events
GET  /api/jobs/{jobId}/stream
POST /api/jobs/{jobId}/retry
POST /api/jobs/{jobId}/cancel
```

### Intelligence

``` text
GET /api/products/{productId}/attributes
GET /api/products/{productId}/sources
GET /api/products/{productId}/documents
GET /api/products/{productId}/conflicts
```

### Conflicts

``` text
GET  /api/conflicts/{conflictId}
POST /api/conflicts/{conflictId}/resolve
POST /api/conflicts/{conflictId}/dismiss
```

### Reports

``` text
POST /api/products/{productId}/reports
GET  /api/products/{productId}/reports
GET  /api/reports/{reportId}
```

### Internal AI

``` text
POST /internal/ai/jobs
POST /internal/jobs/{jobId}/events
POST /internal/jobs/{jobId}/result
POST /internal/jobs/{jobId}/failed
```

Internal endpoints must not be public.

## 15. Security

Use an external identity provider if selected.

Do not store passwords.

The database stores: - auth_provider_id - email - name - avatar_url -
status

`organization_id` is the tenant boundary.

Every protected project/product/job query must verify organization
membership and role.

Roles: - OWNER - ADMIN - MEMBER - VIEWER - STEWARD

## 16. Migration strategy

Use Flyway.

Recommended migrations:

``` text
V1__create_extensions.sql
V2__create_enum_types.sql
V3__create_users.sql
V4__create_organizations.sql
V5__create_organization_members.sql
V6__create_projects.sql
V7__create_products.sql
V8__create_jobs.sql
V9__create_job_events.sql
V10__create_sources.sql
V11__create_documents.sql
V12__create_product_attributes.sql
V13__create_attribute_evidence.sql
V14__create_conflicts.sql
V15__create_conflict_candidates.sql
V16__create_reports.sql
V17__create_indexes.sql
V18__add_product_current_job_fk.sql
```

Use:

``` yaml
spring:
  jpa:
    hibernate:
      ddl-auto: validate
```

Never use `create`, `create-drop`, or `update`.

## 17. Implementation order

1.  Spring Boot foundation
2.  Supabase/PostgreSQL connection
3.  Flyway
4.  user/organization/project/product
5.  CSV ingestion
6.  job/job-event
7.  SSE
8.  AI client
9.  sources/documents
10. attributes/evidence
11. conflicts
12. product intelligence API
13. JSON/CSV export
14. reports
15. security hardening
16. tests/evaluation

## 18. MVP

Must have: - product CRUD - CSV ingestion - jobs - job events - SSE - AI
client - sources - attributes - evidence - conflicts - intelligence
endpoint - JSON/CSV export

Should have: - S3 - reports - retries - RBAC

Later: - advanced Neo4j APIs - OLAP/analytics - complex organization
administration - advanced PDF reporting

## 19. Engineering rules

1.  Never hallucinate product information.
2.  Never use the 252-column CSV as the database model.
3.  Keep attributes dynamic.
4.  Frontend never calls AI backend directly.
5.  Enrichment is asynchronous.
6.  Raw documents are not stored in PostgreSQL.
7.  Conflicting evidence is never silently overwritten.
8.  Internal callbacks are authenticated.
9.  Passwords are not stored.
10. Flyway owns schema changes.
11. Controllers return DTOs, not entities.
12. Every tenant-scoped query is authorized.
13. Preserve provenance.
14. Unknown remains unknown.
