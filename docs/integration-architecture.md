# PRISM — Integration Architecture

> **Purpose**: Document how the three services interact, where contracts are required, and what each boundary looks like.
> This is a design document — no APIs have been implemented yet.

---

## Logical data flow

```
User (browser)
      │
      │  HTTP (REST)
      ▼
┌─────────────────────────┐
│  Spring Boot Backend    │  ← P1 owns
│  (port TBD)             │
│                         │
│  - Receive file/URL     │
│  - Auth (if any)        │
│  - Persist request      │
│  - Call AI service      │
│  - Store result         │
│  - Serve API to UI      │
└───────────┬─────────────┘
            │
            │  HTTP (REST / JSON)
            │  [Contract: InputProductRequest]
            ▼
┌─────────────────────────┐
│  Python AI Service      │  ← P2 + P3 own (same process, separate modules)
│  (port TBD)             │
│                         │
│  ┌─────────────────┐    │
│  │ Ingestion       │◄── │ raw PDF / URL / text
│  └────────┬────────┘    │
│           ▼             │
│  ┌─────────────────┐    │
│  │ Extraction      │    │ ← P2
│  │ Agent           │    │
│  └────────┬────────┘    │
│           ▼             │
│  ┌─────────────────┐    │
│  │ Gap Detection   │    │ ← P2
│  └────────┬────────┘    │
│           ▼             │
│  ┌─────────────────┐    │
│  │ Research / RAG  │    │ ← P2
│  └────────┬────────┘    │
│           ▼             │
│  ┌─────────────────┐    │
│  │ Validation      │    │ ← P3 (deterministic validators called here)
│  │ + Evaluation    │    │
│  └────────┬────────┘    │
│           ▼             │
│  ┌─────────────────┐    │
│  │ Quality Scoring │    │ ← P3
│  └────────┬────────┘    │
│           ▼             │
│  ┌─────────────────┐    │
│  │ Product Intel.  │    │ ← P3 schema / P2 data
│  │ Assembly        │    │
│  └─────────────────┘    │
└───────────┬─────────────┘
            │
            │  HTTP (REST / JSON)
            │  [Contract: ProductIntelligenceResponse]
            ▼
┌─────────────────────────┐
│  Spring Boot Backend    │
│                         │
│  - Store PI result      │
│  - Expose via API       │
└───────────┬─────────────┘
            │
            │  HTTP (REST)
            ▼
┌─────────────────────────┐
│  Next.js Frontend       │
│                         │
│  - Dashboard            │
│  - Conflict viewer      │
│  - Intelligence report  │
└─────────────────────────┘
```

---

## Contract boundaries

### Boundary 1: Browser → Spring Boot

**Direction**: Frontend → Backend  
**Owner**: P1 defines the endpoint; frontend consumes  
**Contract**: `InputProductRequest`  

What it carries:
- upload file (multipart) OR product URL/raw text
- optional metadata (user, session)

Status: **TODO: CONFIRM endpoint path and auth approach with P1**

---

### Boundary 2: Spring Boot → AI Service

**Direction**: P1 backend → Python AI service  
**Owner**: P1 writes the HTTP client; P2 writes the HTTP server  
**Contract**: `AiServiceRequest` (wraps the raw input)  

What it carries:
- raw product input (text, base64 file content, or URL)
- request ID for tracing
- optional configuration flags

Status: **TODO: CONFIRM WITH TEAM — endpoint path, auth token, timeout**

---

### Boundary 3: AI Service → P3 Evaluation (internal)

**Direction**: P2 pipeline → P3 evaluation module  
**Owner**: P3 defines the callable interface; P2 calls it  
**Contract**: `ProductCandidate` → `ValidationResult`  

What it carries (input):
- structured product candidate assembled by P2
- attribute values with source evidence

What it returns (output):
- field-level validation results
- quality metrics
- conflicts
- `needs_human_review` flag

Status: **INTERNAL Python function call — no HTTP needed between P2 and P3**

---

### Boundary 4: AI Service → Spring Boot (response)

**Direction**: Python AI service → P1 backend  
**Owner**: P3 defines the schema; P2 populates it; P1 consumes it  
**Contract**: `ProductIntelligenceResponse`  

What it carries:
- full `ProductIntelligence` object (see `contracts/product_intelligence.schema.json`)
- product fields with normalized values
- per-field confidence, status, provenance
- quality metrics (completeness, verification, conflict, etc.)
- overall Product Health score
- `needs_human_review`

Status: **Schema skeleton in `contracts/` — fields to be finalized as P2 extracts real data**

---

### Boundary 5: Spring Boot → Frontend

**Direction**: P1 backend → Next.js frontend  
**Owner**: P1 defines; frontend consumes  
**Contract**: REST API — wraps `ProductIntelligenceResponse`  

Status: **TODO: CONFIRM WITH P1 — exact API shape may differ from raw AI output**

---

## Deployment topology

> **Not finalized** — confirm with team.

**Option A (simplest for hackathon)**:  
All three processes on one VM — different ports, CORS configured.

**Option B**:  
Spring Boot as the only public-facing port; AI service is internal.

**Recommended for hackathon**: Option A until integration is proven, then collapse if needed.

---

## Key design decisions requiring team confirmation

| # | Decision | Impact |
|---|----------|--------|
| 1 | Port numbers for each service | `.env.example` files |
| 2 | AI service framework (FastAPI vs Flask) | P2 decision |
| 3 | Authentication strategy (none / JWT / API key) | P1 decision, affects all |
| 4 | Async vs sync processing (stream or poll?) | P1/P2 decision |
| 5 | Where P3 validation runs — inside AI service OR as separate call | Affects latency |
| 6 | Storage format for ProductIntelligence in DB | P1 decision |
| 7 | Public deployment target (Railway, Render, self-hosted?) | Team decision |
