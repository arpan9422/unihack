# PRISM — Team Ownership

> **Purpose**: Prevent three developers from implementing the same functionality in parallel.  
> **Last updated**: Phase 0  

---

## Summary table

| Area | P1 (Backend) | P2 (AI/Extraction) | P3 (Evaluation/Quality) |
|------|-------------|-------------------|------------------------|
| Spring Boot API server | ✅ OWNS | ❌ | ❌ |
| Database / persistence | ✅ OWNS | ❌ | ❌ |
| File upload handling | ✅ OWNS | ❌ | ❌ |
| Orchestration / job management | ✅ OWNS | ❌ | ❌ |
| Authentication (if implemented) | ✅ OWNS | ❌ | ❌ |
| HTTP call from backend → AI service | ✅ OWNS (client side) | ✅ OWNS (server side) | ❌ |
| Document ingestion / PDF parsing | ❌ | ✅ OWNS | ❌ |
| LLM extraction pipeline | ❌ | ✅ OWNS | ❌ |
| Gap detection | ❌ | ✅ OWNS | ❌ |
| Web research / RAG | ❌ | ✅ OWNS | ❌ |
| Enrichment pipeline | ❌ | ✅ OWNS | ❌ |
| Deterministic validators | ❌ | ❌ | ✅ OWNS |
| Product Intelligence schema/contract | ❌ | consumes | ✅ OWNS/defines |
| Evaluation / metrics | ❌ | ❌ | ✅ OWNS |
| Golden test fixtures | ❌ | ❌ | ✅ OWNS |
| Quality scoring (Product Health) | ❌ | ❌ | ✅ OWNS |
| Provenance validation | ❌ | ❌ | ✅ OWNS |
| Conflict detection quality | ❌ | produces raw conflicts | ✅ OWNS evaluation |
| Pydantic contract models | ❌ | uses | ✅ OWNS/publishes |
| Next.js frontend | future | ❌ | ❌ |
| Shared `contracts/` JSON schemas | ✅ consumes | ✅ produces | ✅ DEFINES |

---

## P1 — Main Backend

**Technology**: Spring Boot (Java)

**Owns**:
- All `backend/` source code
- REST API surface exposed to the frontend
- Database entities, repositories, migrations
- File upload and storage
- Job/request lifecycle management
- HTTP client that calls the Python AI service
- Application-level configuration and secrets

**Explicitly does NOT own**:
- Any Python AI code
- Extraction, RAG, or LLM logic
- The evaluation/scoring system
- The Product Intelligence contract definition (uses what P3 publishes)
- Frontend screens

**Integration points with P2/P3**:
- Sends uploaded document/product input to the AI service HTTP endpoint
- Receives a `ProductIntelligence` response JSON (as defined in `contracts/`)
- Stores and exposes that response via its own APIs

---

## P2 — AI Extraction / Enrichment Service

**Technology**: Python (FastAPI or similar)

**Owns**:
- All `ai-service/` source code **except** `ai-service/evaluation/`
- Document ingestion (PDF, URL, raw text)
- Extraction Agent — LLM-based attribute extraction
- Gap Detector — identifies missing/incomplete fields
- Research Agent — web search / RAG / retrieval
- Enrichment pipeline — fills gaps with retrieved evidence
- Raw conflict surface (two sources disagree) — produces conflict records
- Explainability output (evidence snippets, source URLs)

**Explicitly does NOT own**:
- The final quality scoring formula (P3 owns this)
- The Pydantic contract models (P3 defines these; P2 must implement to the contract)
- Deterministic rule validators (P3 owns these)
- Spring Boot code
- Frontend code

**Integration points with P1/P3**:
- Exposes one or more HTTP endpoints consumed by P1's backend
- Output must conform to the `ProductIntelligence` contract defined in `contracts/`
- May call P3's `evaluate/validate` endpoint internally before returning response (TBD)

---

## P3 — Data Quality / Evaluation / Contract

**Technology**: Python (within `ai-service/evaluation/`)

**Owns**:
- `ai-service/evaluation/` — all source files
- `contracts/` — all schema definitions
- `docs/` architecture documents related to evaluation
- Golden test fixtures in `ai-service/evaluation/golden/`
- Deterministic validator functions
- Evaluation / metric computation
- Product Intelligence schema (Pydantic + JSON Schema)
- Quality scoring formula and weights (configurable)
- Provenance validation
- Conflict evaluation quality measurement

**Explicitly does NOT own**:
- Spring Boot backend code
- Extraction, RAG, web research code
- Frontend screens
- General vector database setup (unless specifically required for evaluation)
- Database/persistence layer (belongs to P1)

**Integration points with P1/P2**:
- Publishes the `ProductIntelligence` JSON schema that both P1 and P2 must conform to
- Provides `validate_product()` and `calculate_quality()` callable functions that P2 may invoke
- Produces evaluation reports consumed by the team for quality tracking
- Golden test suite acts as the regression CI gate for the whole pipeline

---

## Shared responsibilities

| Item | Decision |
|------|----------|
| `contracts/` JSON schemas | P3 defines; P1 and P2 implement to them |
| API endpoint paths | TODO: CONFIRM WITH TEAM |
| Error response format | TODO: CONFIRM WITH TEAM |
| CI/CD pipeline | Shared; to be established once each skeleton is ready |
| Environment variable names | TODO: CONFIRM WITH TEAM — create a `.env.example` per service |
| Logging format | TODO: CONFIRM WITH TEAM |
| Deployment target | TODO: CONFIRM WITH TEAM — one VM? separate services? |

---

## Explicit non-overlap rules

1. **Only P1** writes Spring Boot code.
2. **Only P2** implements LLM extraction and RAG retrieval.
3. **Only P3** defines the final `ProductIntelligence` JSON schema and quality weights.
4. **Only P3** maintains the golden test fixtures.
5. If P2 needs a validator during development, P2 must call P3's published interface — not reimplement it.
6. If P1 needs quality data, P1 must read it from the `ProductIntelligence` response — not compute it.
7. The `contracts/` directory is owned by P3 but all three people must agree before modifying a published contract version.
