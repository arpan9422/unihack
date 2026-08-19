# AI Service — API Reference, Setup Guide & Architecture

> **PRISM — AI Product Intelligence Copilot**
> The Python AI service (`ai-service/`) turns a small amount of product
> information (brand, model number, etc.) into a fully-enriched, evidence-backed,
> quality-scored product profile using web search, evidence acquisition,
> extraction, gap detection, and optional feedback refinement.

---

## 1. What this service does (and why the APIs exist)

The service answers one question for any industrial / consumer product:

> Given only a few identifying fields (brand, model, description), can we
> automatically discover, extract, verify, and score the *full* attribute
> catalog for that product — with every value traceable to a source?

The pipeline runs through these stages:

```
ProductContext (brand, model, ...)
   │
   ▼
category_resolution   → pick taxonomy profile (dishwasher, pump, electronics, ...)
   ▼
source_discovery      → web search (Jina/SearXNG) → dedupe → rank → select sources
   ▼
evidence_acquisition  → crawl pages (Crawl4AI → Jina Reader → direct HTTPX)
   ▼
attribute_extraction  → structured LLM extraction (concurrent, RAG for large docs)
   ▼
gap_detection         → compare extracted vs. taxonomy-required attributes
   ▼  (optional bounded feedback rounds re-discover only missing fields)
report generation + persistence → canonical JSON (S3) + PostgreSQL + S3 report
```

The **REST APIs are the contract between the Spring Boot backend (P1), the
frontend (P1/P3), and this Python service (P2/P3).** They exist for three reasons:

1. **Submit work** — the backend hands the AI service a product and receives a
   `job_id` immediately (async, durable queue), so it never blocks.
2. **Observe progress** — the backend/frontend polls status and events to show
   a live timeline of the pipeline.
3. **Retrieve results** — after completion, a single canonical
   `ProductIntelligenceResponse` document (schema v0.1.0) is served, identical
   whether you ask by `job_id`, `product_id`, or `report_id`.

---

## 2. API Reference

Base URL: `http://localhost:8000`  (FastAPI interactive docs at `http://localhost:8000/docs`)

### 2.1 `GET /health` — Liveness probe

**Why it exists:** orchestrators (Docker/K8s) need a lightweight, dependency-free
probe to know the process is alive.

| Field | Type | Meaning |
|---|---|---|
| `status` | `string` | Always `"ok"` when the process is up. |

---

### 2.2 `GET /health/ready` — Readiness probe

**Why it exists:** tells load balancers the service is *actually able to serve*
(PostgreSQL and Redis are reachable). Returns `503` if either dependency is down.

| Field | Type | Meaning |
|---|---|---|
| `database` | `object` | Result of `SELECT 1` against PostgreSQL (`ok`, latency, error). |
| `redis` | `object` | Result of a Redis ping (`ok`, latency, error). |

---

### 2.3 `POST /jobs` — Submit a product-intelligence job

**Why it exists:** the primary entry point. Accepts product info + pipeline
configuration, persists an initial job state in Redis, and enqueues the job on a
**durable queue** so a worker can execute it in the background. Returns
immediately (`status: "QUEUED"`) — the caller never blocks.

**Request body (`JobSubmissionRequest`):**

| Field | Type | Required | Meaning |
|---|---|---|---|
| `product_context` | `object` | **yes** | Product info (see below). |
| `project_id` | `UUID` | **yes** | Owning project (links to Spring Boot `projects`). |
| `product_id` | `UUID` | **yes** | Product being enriched (links to `products`). |
| `thread_id` | `string` | no | LangGraph thread ID. Auto-generated UUID if omitted; lets you resume/interrupt the same graph run. |
| `model` | `string` | no | LLM model override for extraction (defaults to `OLLAMA_MODEL`). |
| `max_selected` | `int` | no | Max sources to select per run (default `20`). |
| `include_product_intelligence` | `bool` | no | Run the full PI pipeline (default `true`). |
| `include_product_intelligence_feedback` | `bool` | no | Enable the bounded feedback loop (default `false`). |
| `feedback_model` | `string` | no | LLM model override for feedback rounds. |
| `feedback_max_selected` | `int` | no | Source cap for feedback rounds. |
| `feedback_max_rounds` | `int` | no | Max feedback rounds (capped, default `1`). |
| `persist` | `bool` | no | Persist results to PostgreSQL + S3 (default `false`). |

**`product_context` fields:**

| Field | Type | Meaning |
|---|---|---|
| `product_name` | `string` | Display name / title of the product. |
| `brand` | `string` | Brand (e.g. `Grundfos`, `Frigidaire`). |
| `manufacturer` | `string` | Manufacturer. |
| `model_number` | `string` | Model / MPN / part number (the strongest search key). |
| `category` | `string` | Product category (e.g. `Pumps`, `Dishwashers`). |
| `description` | `string` | Free-text description. |
| `sku` | `string` | Seller SKU. |
| `upc` / `ean` / `gtin` | `string` | Barcodes. |
| `extra` | `object` | Any additional key/value metadata (accepted freely). |

> **Alias mapping:** the schema accepts common dataset spellings and maps them
> automatically (`Part_Number` → `model_number`, `MFG_PART_NUM`,
> `part_description`, `trade_name`, `E1_Brand`, `sku_or_id`, etc.). At least one
> identifying field must be non-empty, otherwise `422`.

**Response (`JobSubmittedResponse`):**

| Field | Type | Meaning |
|---|---|---|
| `job_id` | `string` | Unique job identifier (use it to poll status/events/result). |
| `thread_id` | `string` | LangGraph thread ID for the run. |
| `project_id` | `string` | Echo of the project. |
| `product_id` | `string` | Echo of the product. |
| `status` | `string` | Always `"QUEUED"` at submission. |
| `message` | `string` | `"Job queued for execution"`. |

---

### 2.4 `GET /jobs/{job_id}` — Job status

**Why it exists:** lets the frontend/backend render a progress bar and surface
errors. Reads the live job state from Redis.

| Field | Type | Meaning |
|---|---|---|
| `job_id` / `thread_id` / `project_id` / `product_id` | `string` | Identity of the job. |
| `status` | `string` | `QUEUED` → `IN_PROGRESS` → `COMPLETED` (or `FAILED`). |
| `current_stage` | `string` | Active pipeline stage (e.g. `source_discovery`, `attribute_extraction`). |
| `progress` | `int` | 0–100 percent. |
| `error_code` | `string` | Machine-readable error code, if failed. |
| `error_message` | `string` | Human-readable failure reason. |
| `result_summary` | `object` | Extraction summary when completed (optional). |
| `input_snapshot` | `object` | Copy of the original request for traceability. |

---

### 2.5 `GET /jobs/{job_id}/events` — Job event timeline

**Why it exists:** provides an audit trail of every lifecycle event
(queued → stage start → stage complete → finished) so UIs can show *what*
happened and *when*.

| Field | Type | Meaning |
|---|---|---|
| `job_id` | `string` | Job identifier. |
| `events` | `array` | Chronological event list. |
| `events[].event_type` | `string` | Event kind (e.g. `job_queued`, `stage_completed`). |
| `events[].stage` | `string` | Pipeline stage the event belongs to. |
| `events[].message` | `string` | Human-readable message. |
| `events[].progress` | `int` | Progress at that moment. |
| `events[].payload` | `object` | Stage-specific data (counts, results). |

---

### 2.6 `GET /jobs/{job_id}/result` — Canonical result for a job

**Why it exists:** the single source of truth for a finished job's output. It
prefers the persisted canonical report artifact (PostgreSQL `reports.storage_path`
→ S3), falls back to the product's latest completed report, and returns the full
`ProductIntelligenceResponse`.

**Behaviors:**
- `404` if the job (or a completed report) does not exist.
- `409` if the job is not yet `COMPLETED` or if it `FAILED` (with the error).

**Response — `ProductIntelligenceResponse` (schema v0.1.0):**

| Field | Type | Meaning |
|---|---|---|
| `request_id` | `string` | Trace ID linking the response to the originating request. |
| `schema_version` | `string` | Contract version (`0.1.0`). |
| `product` | `object` | Core + extracted fields, each with value, confidence, status, provenance. |
| `product.mpn/brand/manufacturer/title/...` | `CanonicalAttributeField` | `value`, `normalized_value`, `confidence` (0–1), `status` (verified/candidate/missing/conflicting/...), `sources[]`, `conflicts[]`, `reason`. |
| `product.attributes` | `object` | Map of `attribute_name → CanonicalAttributeField` for everything else. |
| `quality` | `object` | Health metrics: `completeness`, `verification`, `conflict`, `documentation_coverage`, `overall_product_health` (all 0–1) + `needs_human_review`. |
| `provenance` | `array` | Every evidence source used: `source_type`, `url`, `evidence`, `stage`, `timestamp`. |
| `conflicts` | `array` | Detected disagreements: `field`, `competing_values[]`, `conflict_type`, `selected_value`, `requires_human_review`. |
| `validation` | `object` | `status` (valid/invalid/needs_review), `errors[]`, `warnings[]`. |

---

### 2.7 `POST /jobs/execute` — Synchronous execution (testing/internal)

**Why it exists:** convenience for tests and local debugging — it blocks until
the whole pipeline finishes and returns the final status instead of a `job_id`.
Production callers should prefer `POST /jobs`.

**Request:** same `JobSubmissionRequest` as `POST /jobs`.

**Response (`JobExecutionResponse`):**

| Field | Type | Meaning |
|---|---|---|
| `status` | `string` | Final status (`COMPLETED`, `FAILED`, ...). |
| `thread_id` / `job_id` / `project_id` / `product_id` | `string` | Identifiers of the run. |
| `error` | `string` | Error message if failed. |
| `persisted` | `bool` | Whether results were written to PostgreSQL/S3. |
| `persistence_error` | `string` | Persistence failure reason, if any. |

---

### 2.8 `GET /products/{product_id}/intelligence` — Canonical product intelligence

**Why it exists:** the read model for the *frontend*. Instead of knowing about
jobs, consumers just ask "what do we know about product X?" and get the canonical
report for that product (the most recent completed one).

| Field | Type | Meaning |
|---|---|---|
| `(body)` | `ProductIntelligenceResponse` | Identical schema to §2.6. |

**Behaviors:** `404` if the product or its completed report is missing; `503` if
the database is not configured.

---

### 2.9 `GET /reports/{report_id}` — Report metadata + content

**Why it exists:** a management/audit endpoint. Given a persisted `reports` row,
return its metadata (type, format, status, storage location, size, timestamps)
and the canonical content when the report is `COMPLETED`.

| Field | Type | Meaning |
|---|---|---|
| `id` | `UUID` | Report identifier. |
| `product_id` / `project_id` / `job_id` | `UUID` | Linkages to the originating entities. |
| `report_type` | `enum` | `COMPLIANCE`, `GAP_ANALYSIS`, `EXPORT_SUMMARY`, `AUDIT_TRAIL`, `QUALITY_SCORE`. |
| `report_format` | `enum` | `PDF`, `JSON`, `CSV`, `HTML`. |
| `status` | `enum` | `PENDING`, `GENERATING`, `COMPLETED`, `FAILED`. |
| `storage_path` | `string` | Key of the artifact in S3-compatible storage. |
| `file_size` | `int` | Artifact size in bytes. |
| `created_at` / `updated_at` | `datetime` | Row timestamps. |
| `content` | `object` | `ProductIntelligenceResponse` when `COMPLETED` + JSON; otherwise `null`. |

---

## 3. Setup Guide

### 3.1 Prerequisites

- **Python 3.12** (the codebase and Dockerfile target 3.12).
- **Redis** — dedicated instance for checkpoints/job queue (`redis://localhost:6380` in the example).
- **PostgreSQL** — Supabase (same DB the Spring Boot backend uses; Flyway owns the schema, this service only reads/writes data).
- **Docker** — only for the self-hosted search + scraping services (SearXNG, Crawl4AI).
- **Ollama Cloud API key** — the runtime LLM (Kimi K2.6).
- *(Optional)* Qdrant, Neo4j, S3 — for vector RAG, knowledge graph, and evidence storage.

### 3.2 Environment configuration

```bash
cd ai-service
cp .env.example .env
# edit .env and fill in real values
```

Key variables (see `.env.example` for the full annotated list):

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Supabase Postgres DSN (SSL enforced automatically). |
| `REDIS_URL` | Dedicated Redis for LangGraph checkpoints + durable job queue. |
| `LLM_PROVIDER` / `OLLAMA_API_KEY` / `OLLAMA_MODEL` | Runtime LLM (default `ollama` + `kimi-k2.6`). |
| `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION` | RAG embeddings (`sentence_transformers`, model `BAAI/bge-base-en-v1.5`, dim `768`). |
| `LANGFUSE_ENABLED` + keys | Observability/tracing (off by default; app still runs if unreachable). |
| `SEARCH_PROVIDER` / `JINA_API_KEY` | Search: Jina is primary; set `searxng` + `SEARXNG_URL` for the self-hosted fallback. |
| `CRAWL4AI_URL` | Scraping server (Chromium/Playwright lives there, not in this container). |
| `NEO4J_URI` / user / pass | Knowledge graph (falls back to in-memory when unset/local). |
| `S3_ENDPOINT` / `S3_BUCKET` / keys | Evidence + report artifact storage (falls back to in-memory). |
| `VECTOR_STORE_PROVIDER` / `VECTOR_STORE_URL` / `VECTOR_STORE_DIMENSION` | RAG vector store (`qdrant` recommended, dim must match embeddings). |

### 3.3 Install dependencies

```bash
cd ai-service
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> Note: `paddlepaddle`/`paddleocr` are included for OCR document parsing and are
> large; skip them (or use a slim requirements file) if you don't need OCR.

### 3.4 Start infrastructure (SearXNG + Crawl4AI)

```bash
# from repo root
docker compose up -d

# verify
curl "http://localhost:8888/search?q=test&format=json"   # SearXNG
curl "http://localhost:11235/"                            # Crawl4AI
```

Also start Redis and Qdrant if not already running:

```bash
redis-server --port 6380
docker run -d --name qdrant -p 6333:6333 -p 6334:6334 qdrant/qdrant:latest
```

### 3.5 Run the API

```bash
cd ai-service
source .venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://localhost:8000/docs` (Swagger) to try every endpoint interactively.

### 3.6 Run the test suite

```bash
cd ai-service
source .venv/bin/activate
python -m pytest -q          # full suite
python -m pytest tests/test_job_execution.py -q   # single file
```

### 3.7 Containerized production build

```bash
cd ai-service
docker build -t prism-ai-service .
docker run --env-file .env -p 8000:8000 prism-ai-service
```

> The Dockerfile runs **one worker** (`--workers 1`) deliberately — the durable
> background job queue assumes a single-process model. Healthcheck pings
> `/health` every 30s.

---

## 4. AI Service file structure

```
ai-service/
├── .env.example                 # All environment variables, annotated
├── Dockerfile                   # Production image (Python 3.12 slim, 1 worker)
├── requirements.txt             # Pinned Python dependencies
├── pytest.ini                   # Pytest config (asyncio strict mode, etc.)
├── conftest.py                  # Shared pytest fixtures/patches
├── run_controlled_e2e.py        # Controlled real end-to-end runner (not auto-run)
├── controlled_e2e_output.json   # Sample output from the controlled E2E run
├── app/
│   ├── main.py                  # FastAPI app, lifespan, CORS, router registration
│   ├── core/
│   │   └── config.py            # Settings + environment-derived config (LLM, storage, ...)
│   ├── db/
│   │   ├── connect.py           # DB connectivity checks (used by /health/ready)
│   │   ├── database.py          # Async engine/session factory (reads existing schema only)
│   │   └── schema.py            # Schema helpers (never migrates — Flyway owns schema)
│   ├── graph/
│   │   ├── graph.py             # LangGraph state machine (all stage nodes + build_graph)
│   │   ├── state.py             # GraphState definition + merge reducers
│   │   ├── input.py             # Initial-state construction
│   │   ├── tracing.py           # Langfuse span/observation context manager
│   │   ├── checkpointer.py      # Redis-backed LangGraph checkpointer
│   │   └── (job flow)           # decompose: category → discovery → ... → feedback loop
│   ├── modules/                 # One package per pipeline capability
│   │   ├── source_discovery/    # Search orchestration, planner, selector, URL dedup
│   │   ├── evidence_acquisition/# Crawl4AI→Jina→HTTPX fetch, batch, evidence models
│   │   ├── document_parsing/    # PDF/markdown/HTML/OCR parsing
│   │   ├── attribute_extraction/# LLM extraction, taxonomy profiles, normalize/validate
│   │   ├── gap_detection/       # Compare extracted vs. required attributes
│   │   ├── targeted_discovery/  # Feedback-round re-discovery for missing fields
│   │   ├── targeted_reanalysis/ # Merge newly-extracted data into existing profile
│   │   ├── product_intelligence# Canonical report model + report builder + feedback
│   │   ├── evidence_intelligence# RAG indexing + knowledge-graph ingestion
│   │   ├── knowledge_graph/     # Neo4j / in-memory graph ingestion
│   │   ├── rag/                 # Vector retrieval
│   │   └── web_interaction/     # Page interaction models (retired Firecrawl boundary)
│   ├── routes/                  # HTTP layer
│   │   ├── health.py            # /health, /health/ready
│   │   ├── jobs.py              # POST /jobs, GET /jobs/{id}(/events|/result), POST /jobs/execute
│   │   ├── products.py          # GET /products/{id}/intelligence
│   │   └── reports.py           # GET /reports/{id}
│   ├── schemas/                 # API request/response models
│   │   ├── job_submission.py    # Job request + response schemas
│   │   ├── report.py            # ReportDetailResponse
│   │   └── enums.py             # Shared enums (statuses, types, formats)
│   └── services/                # Infrastructure adapters
│       ├── jobs/                # execution.py (execute_ai_job), queue.py (durable queue/worker)
│       ├── llm/                 # base.py + ollama_provider.py (structured output w/ retry)
│       ├── web_acquisition/     # jina_client, searxng_client, crawl4ai_client, models
│       ├── trailsearch/         # Search orchestration (Jina → SearXNG fallback)
│       ├── embedding/           # sentence-transformers / in-memory embeddings
│       ├── vector/              # Qdrant / Pinecone / in-memory vector store
│       ├── storage/             # S3-compatible / in-memory blob storage
│       ├── neo4j/               # Knowledge-graph service
│       ├── redis/               # Redis connection + job state helpers
│       └── observability/       # Langfuse client (trace metadata)
└── tests/                       # Unit/integration tests (mocked externals)
    ├── test_job_execution.py    # /jobs/execute contract + kwargs wiring
    ├── test_source_discovery.py # SearchExecutor, selector, planner
    ├── test_graph*.py           # LangGraph nodes + tracing + decomposed stages
    ├── test_llm.py              # Ollama provider (structured output, retries)
    ├── test_web_acquisition.py  # Jina/SearXNG/Crawl4AI clients
    ├── ... (100+ files, all mocked — no live credentials)
```

### Flow of a request through the code

```
POST /jobs
  → routes/jobs.py submit_job()
      → services/jobs/queue.py create_job_state() + enqueue_job_durable()
  (background worker)
      → services/jobs/execution.py execute_ai_job()
          → graph/graph.py build_graph(decomposed=True) → graph.ainvoke(state)
              → category_resolution → source_discovery → evidence_acquisition
                → attribute_extraction → gap_detection → [feedback rounds] → process
          → report build + persist (PostgreSQL `jobs`/`reports`, S3 artifact)
GET /jobs/{id}/result  → reads reports.storage_path → S3 → ProductIntelligenceResponse
```

---

## 5. Common questions

- **Why two job endpoints (`POST /jobs` and `POST /jobs/execute`)?**
  `POST /jobs` is the production async path (returns instantly, durable queue).
  `POST /jobs/execute` blocks synchronously and is kept for tests/debugging.

- **Why is there both `/jobs/{id}/result` and `/products/{id}/intelligence`?**
  Job-scoped retrieval (audit: "what did *this run* produce?") vs. product-scoped
  retrieval ("what do we currently know about this product?"). Both return the
  same canonical schema.

- **Why does the schema only read the database?**
  Flyway (Spring Boot side) owns the schema. This service never creates/alters
  tables — it reads `jobs`/`reports`/`products` and writes data through the same
  tables.

- **Why Redis?** LangGraph checkpoints, durable job queue, and live job state all
  live in Redis so a restart can resume/recover jobs (see `recover_stuck_jobs`).