# PRISM — Phase 0 Completion Report

## 1. Current repository state (before Phase 0)

| Item | State |
|------|-------|
| Git repository | ❌ None — initialized during Phase 0 |
| Build tools | ❌ None |
| Source code | ❌ None |
| Existing structure | `.ai/context/` (9 context files) + `references/` (3 files) |
| Config files | ❌ None |

---

## 2. Structure created

```
PRISM/
├── .gitignore                                  ← covers Python, Java, Node, IDE, secrets
├── README.md                                   ← monorepo overview + quick start
│
├── frontend/
│   └── README.md                               ← placeholder, P1 initializes in Phase 1
│
├── backend/
│   └── README.md                               ← placeholder, P1 initializes in Phase 1
│
├── ai-service/
│   ├── README.md
│   ├── requirements.txt                        ← P2 + P3 dependencies (P2 adds LLM libs)
│   ├── .env.example                            ← env variable template for all three teams
│   └── evaluation/                             ← P3 OWNS THIS ENTIRELY
│       ├── __init__.py
│       ├── schemas.py                          ← Pydantic models (ProductIntelligence, etc.)
│       ├── validators.py                       ← deterministic validator signatures
│       ├── normalizers.py                      ← value normalizer signatures
│       ├── metrics.py                          ← metric computation signatures
│       ├── evaluator.py                        ← evaluate(expected, actual) signature
│       ├── quality_score.py                    ← Product Health scoring signature
│       ├── config/
│       │   └── weights.yml                     ← configurable scoring weights
│       ├── golden/
│       │   └── README.md                       ← fixture rules (no synthetic data!)
│       ├── reports/
│       │   └── README.md                       ← gitignored generated output
│       └── tests/
│           ├── __init__.py
│           └── test_evaluation_skeleton.py     ← smoke tests + Phase 3/5 stubs (skipped)
│
├── contracts/
│   ├── README.md                               ← all 6 contracts identified
│   ├── product_intelligence.schema.json        ← master JSON Schema 0.1.0
│   └── mock/
│       └── MOCK-001.json                       ← synthetic dev fixture (NOT ground truth)
│
├── docs/
│   ├── team-ownership.md                       ← P1/P2/P3 boundaries + non-overlap rules
│   ├── integration-architecture.md             ← service flow + 5 contract boundaries
│   └── development-sequence.md                 ← Phase 0→7 dependency-ordered plan
│
├── references/                                 ← unchanged, read-only
│   ├── Unihack Solution Guide.md
│   ├── Unilog Sample Dataset_Sample Output - Delivery Items.csv
│   └── Unilog Sample Dataset_Sample Output - Input.csv
│
└── .ai/context/                                ← unchanged, read-only
    └── (9 context files)
```

---

## 3. Files created

| File | Purpose |
|------|---------|
| `.gitignore` | Prevents secrets, build artifacts, env files from being committed |
| `README.md` | Root monorepo README |
| `frontend/README.md` | P1 placeholder |
| `backend/README.md` | P1 placeholder with setup notes |
| `ai-service/README.md` | P2+P3 AI service overview |
| `ai-service/requirements.txt` | Python deps with ownership comments |
| `ai-service/.env.example` | Env template for all three teams |
| `ai-service/evaluation/__init__.py` | P3 package declaration |
| `ai-service/evaluation/schemas.py` | **Pydantic contract models — all enums, AttributeField, QualityMetrics, ProductIntelligenceResponse, EvaluationResult** |
| `ai-service/evaluation/validators.py` | Deterministic validator signatures + KNOWN_PLACEHOLDERS |
| `ai-service/evaluation/normalizers.py` | Normalizer signatures |
| `ai-service/evaluation/metrics.py` | Metric computation signatures |
| `ai-service/evaluation/evaluator.py` | evaluate() signature |
| `ai-service/evaluation/quality_score.py` | calculate_quality(), validate_product() signatures |
| `ai-service/evaluation/config/weights.yml` | Configurable scoring weights |
| `ai-service/evaluation/golden/README.md` | Fixture rules (no synthetic data) |
| `ai-service/evaluation/reports/README.md` | Generated output placeholder |
| `ai-service/evaluation/tests/__init__.py` | Test package |
| `ai-service/evaluation/tests/test_evaluation_skeleton.py` | Smoke tests + Phase 3/5 stubs |
| `contracts/README.md` | All 6 contracts identified with field table |
| `contracts/product_intelligence.schema.json` | JSON Schema 0.1.0 — master contract |
| `contracts/mock/MOCK-001.json` | Synthetic dev fixture (clearly labelled NOT ground truth) |
| `docs/team-ownership.md` | Full ownership table + non-overlap rules |
| `docs/integration-architecture.md` | Service topology + 5 contract boundaries |
| `docs/development-sequence.md` | Phase 0→7 sequence with dependency rationale |

---

## 4. Team ownership decisions

| Decision | Outcome |
|----------|---------|
| Who defines the ProductIntelligence contract? | **P3** |
| Who populates the contract? | **P2** |
| Who consumes the contract? | **P1** (HTTP) + **Frontend** |
| Who owns `ai-service/evaluation/`? | **P3 exclusively** |
| Who owns `ai-service/` (everything else)? | **P2** |
| Who owns `backend/`? | **P1 exclusively** |
| Who owns `frontend/`? | **P1** (initially) |
| Who owns `contracts/`? | **P3 defines; all review before version bumps** |
| P2 validators during development | **Must call P3's interface, not reimplement** |

---

## 5. Integration boundaries

Five contract boundaries identified:

| # | Boundary | Contract | Status |
|---|----------|----------|--------|
| 1 | Browser → Spring Boot | `InputProductRequest` | TODO: P1 defines endpoint |
| 2 | Spring Boot → AI Service | `AiServiceRequest` | TODO: agree on path + auth |
| 3 | P2 pipeline → P3 evaluation (internal) | `ProductCandidate → ValidationResult` | **Internal Python call** |
| 4 | AI Service → Spring Boot | `ProductIntelligenceResponse` | **Schema skeleton created** |
| 5 | Spring Boot → Frontend | REST API (wraps PI response) | TODO: P1 defines |

---

## 6. Contracts identified

| Contract | File | Status |
|----------|------|--------|
| `InputProductRequest` | `contracts/input_product_request.schema.json` | TODO Phase 1 |
| `ProductCandidate` | `contracts/product_candidate.schema.json` | TODO Phase 1 |
| `ValidationResult` | In `product_intelligence.schema.json` | **Schema skeleton done** |
| `QualityMetrics` | In `product_intelligence.schema.json` | **Schema skeleton done** |
| `ProductIntelligenceResponse` | `contracts/product_intelligence.schema.json` | **Schema skeleton done** |
| `EvaluationResult` | `contracts/evaluation_result.schema.json` | TODO Phase 3 |

---

## 7. What P1 should implement next (Phase 1)

1. **Generate a Spring Boot project** in `backend/` using Spring Initializr
   - Dependencies: Spring Web, Spring Boot Actuator, Spring Data JPA (or MongoDB — TBD)
   - Commit `pom.xml` / `build.gradle`

2. **First working endpoint**: `GET /api/health → 200 OK`

3. **application.yml** with:
   - `server.port` (confirm with team)
   - `ai-service.base-url` placeholder

4. **Stub the AI service call** — return `contracts/mock/MOCK-001.json` hardcoded

5. **Confirm open questions** (see section 10 below)

---

## 8. What P2 should implement next (Phase 1)

1. **Create FastAPI (or Flask) skeleton** in `ai-service/`
   - `main.py` with `GET /health → 200 OK`
   - Add to `requirements.txt`

2. **Add LLM dependencies** to `requirements.txt` (Gemini free tier or Groq)

3. **Read `contracts/product_intelligence.schema.json`** — understand what your pipeline must output

4. **Add document processing dependencies** (`pypdf2` or `pdfplumber`, `beautifulsoup4`, etc.)

5. **Start ingestion skeleton** that accepts `InputProductRequest` (shape in `contracts/README.md`)

6. **Phase 2**: produce a raw `ProductCandidate` from a test document — then P3 reviews against the schema

---

## 9. What P3 should implement next (Phase 1 + 3)

**Phase 1 (immediate)**:
1. Install Python dependencies: `pip install -r ai-service/requirements.txt`
2. Verify smoke tests pass: `cd ai-service && pytest evaluation/tests/ -v`
3. Review `contracts/product_intelligence.schema.json` with team
4. Update schema fields once P2 runs first extraction (add/remove fields as needed)

**Phase 3 (after dataset profiler)**:
1. Implement `validators.py` functions (all currently `NotImplementedError`)
2. Implement `normalizers.py` functions
3. Create 5–10 golden fixtures in `evaluation/golden/` from real dataset
4. Write unit tests for all validators

---

## 10. Open questions requiring team decisions

| # | Question | Impact |
|---|----------|--------|
| 1 | What ports do the backend and AI service use? | `.env.example`, CORS config |
| 2 | AI service framework: FastAPI or Flask? | P2 decision; affects `requirements.txt` |
| 3 | Authentication: none, API key, or JWT? | P1 decision; affects all three teams |
| 4 | Async (stream/webhook) or sync (request/response)? | P1/P2 decision; affects UI |
| 5 | Where does P3 validation run — inside P2's pipeline or as a separate step? | Affects service latency and deployment |
| 6 | How is `ProductIntelligence` stored in the database? | P1 decision (JSON column vs structured) |
| 7 | Public deployment target (Railway, Render, self-hosted VM)? | Affects final CI/CD |
| 8 | What are the exact character limits for title, short_description, long_description? | Unilog content guidelines — P3 needs this for validators |
| 9 | Final `commerce_readiness` metric definition? | P3 needs team input before Phase 5 |
| 10 | Final scoring weights in `weights.yml`? | Team agreement needed before Phase 5 |

---

> **Phase 0 is complete. Waiting for team review and Phase 1 instruction.**
