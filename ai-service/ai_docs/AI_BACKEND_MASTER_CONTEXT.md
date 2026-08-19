# AI Product Intelligence Backend — Master Context & Implementation Plan

> **Purpose:** This file is the canonical context document for the Python AI backend of the **AI-Powered Product Intelligence for Industrial Commerce / Code Archaeology-style product intelligence system**.
>
> **Use this file as the source of truth when changing IDEs, AI coding assistants, agents, prompts, implementation order, or development environments.**
>
> **Primary development assistant:** OpenCode CLI  
> **Preferred coding model:** DeepSeek V4 Flash (exact provider/model ID must be verified in the current OpenCode model list; do not guess the ID)  
> **Backend language:** Python  
> **API framework:** FastAPI  
> **Agent orchestration:** LangGraph  
> **LLM observability/evaluation:** Langfuse  
> **Web discovery/scraping/browser interaction:** SearXNG (search) + Crawl4AI (scrape/crawl) via the WebAcquisitionService boundary  
> **Relational database:** Supabase PostgreSQL  
> **Short-term memory / LangGraph checkpointing:** Redis  
> **Knowledge graph:** Neo4j  
> **Vector retrieval:** Vector store as selected by the project (initial implementation should keep this behind an abstraction)  
> **Raw evidence/object storage:** S3-compatible storage, with AWS S3 as the target architecture  
> **Frontend:** Next.js  
> **Primary application/backend authorization layer:** Existing Spring Boot backend  
>
> **Important:** This document describes the intended architecture and implementation sequence. It does not authorize inventing database columns, APIs, or external-service behavior that is not defined by the project schema/contracts.

---

# 1. Project Overview

## 1.1 Problem

The system starts with minimal product information such as:

- Product name
- Company / brand
- Optional category
- Optional model / SKU
- Optional manufacturer hint
- Optional additional clue

The system must autonomously discover reliable product/manufacturer sources, interact with websites, collect evidence, parse documents and web pages, extract structured product attributes, identify missing/conflicting fields, enrich missing information using search/RAG, validate the extracted values, resolve conflicts, construct a provenance-aware knowledge graph, and finally expose an explainable product intelligence record.

## 1.2 Main objective

Build a **fault-tolerant, observable, evidence-first AI backend** that can transform minimal product input into:

- Structured product attributes
- Field-level values
- Source citations
- Evidence spans
- Confidence scores
- Missing-field information
- Conflicting candidate values
- Validation results
- Resolved values
- Provenance relationships
- Knowledge graph entities/relationships
- Explainable reports
- Frontend/API-ready output

The system must never behave like a black-box chatbot. Every important extracted value should be traceable to evidence.

---

# 2. High-Level Architecture

The target pipeline is:

```text
Minimal Product Input
        |
        v
1. Source Discovery Agent
        |
        v
2. Web Interaction Agent
        |
        v
3. Evidence Acquisition
        |
        v
4. Document & Web Parsing
        |
        v
5. Extraction Agent
        |
        v
6. Gap Detection
        |
        v
7. Enrichment Agent
        |
        v
8. Validation Layer
        |
        v
9. Conflict Detection
        |
        v
10. Resolution / Human Review
        |
        v
11. Knowledge Graph
        |
        v
12. Explainability & Report
        |
        +------------------------------+
        |                              |
        v                              v
PostgreSQL / Supabase             Neo4j
        |
        +---- S3 evidence
        |
        +---- Vector store
        |
        +---- Redis state/checkpoints
        |
        +---- Langfuse observability
        |
        v
REST / GraphQL / Frontend
```

The architecture image explicitly separates the **Intelligence Pipeline**, **Data Layer**, **Observability**, **Cross-Cutting concerns**, and **Outputs**. The implementation should preserve those boundaries.

---

# 3. Important Architectural Decisions

## 3.1 LangGraph is the orchestration engine

LangGraph is responsible for:

- Graph topology
- Node execution
- Conditional routing
- State propagation
- Checkpoints
- Resumption
- Human-in-the-loop interrupts
- Fault-tolerant execution
- Subgraphs where useful

Do NOT use LangGraph merely as a wrapper around one LLM call.

Each major pipeline phase should be represented as a graph node or subgraph.

Recommended top-level graph:

```text
START
  |
  v
validate_input
  |
  v
source_discovery
  |
  v
web_interaction
  |
  v
evidence_acquisition
  |
  v
parsing
  |
  v
extraction
  |
  v
gap_detection
  |
  +---- no gaps/conflicts ---> validation
  |
  +---- gaps -------------> enrichment
                              |
                              v
                           validation
                              |
                              v
                        conflict_detection
                              |
                              +---- high confidence ---> resolution
                              |
                              +---- conflict -------> human_review
                                                         |
                                                         v
                                                      resolution
                                                         |
                                                         v
                                                    knowledge_graph
                                                         |
                                                         v
                                                       report
                                                         |
                                                         v
                                                        END
```

LangGraph persistence should be treated as a first-class reliability mechanism. Its checkpoint model is specifically designed for state persistence, resumption, human-in-the-loop workflows, time-travel debugging, and fault tolerance.

---

# 4. Redis Strategy

## 4.1 Redis is NOT the system of record

Redis should be used for:

- LangGraph checkpoints
- Short-lived session state
- Temporary execution metadata
- Locks where required
- Rate-limit state if needed
- Short-lived caching
- Job progress acceleration

Supabase PostgreSQL remains the durable business/data store.

S3 remains the durable raw-evidence/object store.

Neo4j remains the durable graph store.

Vector storage remains the retrieval store.

## 4.2 LangGraph checkpointing

Use the Redis LangGraph checkpointer package rather than inventing a custom checkpoint table.

Conceptually:

```text
thread_id
    |
    +-- checkpoint 1: input validated
    +-- checkpoint 2: sources discovered
    +-- checkpoint 3: web interaction completed
    +-- checkpoint 4: evidence acquired
    +-- checkpoint 5: parsing completed
    +-- checkpoint 6: extraction completed
    +-- ...
```

If a node fails after a successful previous checkpoint, the graph should resume from the latest valid state rather than starting the entire pipeline again.

## 4.3 Memory

Use Redis/LangGraph Store for short-term execution memory.

Do NOT put permanent product facts only in Redis.

Permanent facts belong in PostgreSQL/Neo4j and must have provenance.

---

# 5. Langfuse Strategy

Langfuse is the observability layer for the AI pipeline.

Every graph run should have:

- Trace ID
- Run ID
- Thread ID
- Product ID
- Project ID where applicable
- Node/agent name
- Model name
- Prompt/version information
- Tool calls
- Input/output metadata
- Latency
- Token usage
- Cost where available
- Error information
- Retry information
- Evaluation scores

Recommended trace hierarchy:

```text
Product Intelligence Run
|
+-- Source Discovery
|   +-- SearXNG search (via TrailSearch)
|   +-- LLM ranking
|
+-- Web Interaction
|   +-- Crawl4AI interaction
|
+-- Evidence Acquisition
|
+-- Parsing
|   +-- PDF
|   +-- OCR
|   +-- HTML
|
+-- Extraction
|   +-- LLM
|   +-- spaCy
|   +-- rules
|
+-- Gap Detection
|
+-- Enrichment
|   +-- Search
|   +-- RAG
|
+-- Validation
|
+-- Conflict Detection
|
+-- Resolution
|
+-- Knowledge Graph
|
+-- Report
```

Langfuse should be integrated early, not added at the end. This allows debugging every agent while development is happening.

Langfuse currently supports LangGraph integration and can visualize agent graphs from LangGraph traces.

---

# 6. Web Acquisition Strategy

The web acquisition boundary is split between two self-hosted services,
exposed to the pipeline through the provider-independent
``WebAcquisitionService`` abstraction:

- **SearXNG** — web search (JSON API, no API key/credits).
- **Crawl4AI** — scraping, browser interaction, and bounded crawling
  (Chromium/Playwright runtime lives inside the Crawl4AI container).

The internal **TrailSearch** library orchestrates search retrieval
(normalization, deduplication, ranking, caching) for Source Discovery.

Use the boundary for:

### Search

Find:

- Manufacturer websites
- Product pages
- Datasheets
- Manuals
- Technical documentation
- Distributor pages
- Relevant documents

### Scrape

Extract:

- Product page text
- HTML
- Markdown
- Structured data where available
- Metadata
- Links

### Interact

Use browser interaction for dynamic pages that require:

- Clicking
- Filling forms
- Selecting variants
- Navigating product configurators
- Loading dynamic content

### Crawl

Use selectively for:

- Manufacturer documentation sections
- Product documentation trees
- Manuals
- Product families

Do not crawl entire domains by default.

The discovery agent should first identify the most likely relevant pages, then the interaction/acquisition stages should retrieve only the evidence required.

---

# 7. Evidence-First Principle

This is one of the most important project rules.

Never create a final product attribute without tracking:

```text
value
source
source_url
document
source_span / page / location
extraction_method
confidence
timestamp
```

Example conceptual record:

```json
{
  "attribute": "operating_temperature",
  "value": "-20 to 60 C",
  "source": "manufacturer_datasheet.pdf",
  "source_url": "https://...",
  "source_span": "page 4",
  "method": "llm+rule",
  "confidence": 0.94
}
```

The exact fields must follow the existing project schema/contracts.

---

# 8. Existing Repository Structure

Current Python AI service structure shown in the project:

```text
ai-service/
├── app/
│   ├── db/
│   │   ├── __init__.py
│   │   ├── connect.py
│   │   ├── database.py
│   │   └── schema.py
│   │
│   ├── modules/
│   │   ├── conflict/
│   │   │   ├── agent.py
│   │   │   └── graph.py
│   │   │
│   │   ├── extraction/
│   │   │   ├── agent.py
│   │   │   ├── graph.py
│   │   │   ├── pint.py
│   │   │   └── spaCy.py
│   │   │
│   │   ├── gap_detection/
│   │   │   ├── rag/
│   │   │   │   └── embedding.py
│   │   │   ├── agent.py
│   │   │   ├── graph.py
│   │   │   └── readme.md
│   │   │
│   │   ├── parsing/
│   │   │   ├── parsers/
│   │   │   │   ├── Docling.py
│   │   │   │   ├── PaddleOCR.py
│   │   │   │   └── PyMuPDF.py
│   │   │   ├── rag/
│   │   │   │   ├── chunking.py
│   │   │   │   └── embedding.py
│   │   │   └── parsing.py
│   │   │
│   │   ├── Source_discovery/
│   │   │   ├── agent.py
│   │   │   └── graph.py
│   │   │
│   │   ├── validation/
│   │   │   ├── agent.py
│   │   │   └── graph.py
│   │   │
│   │   └── web_Interaction/
│   │       ├── agent.py
│   │       ├── graph.py
│   │       └── stream_to_s3.py
│   │
│   ├── routes/
│   │   ├── __init__.py
│   │   └── health.py
│   │
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── conflict.py
│   │   ├── document.py
│   │   ├── enums.py
│   │   ├── evidence.py
│   │   ├── job.py
│   │   ├── organization.py
│   │   ├── product_attribute.py
│   │   ├── product.py
│   │   ├── project.py
│   │   ├── report.py
│   │   └── source.py
│   │
│   ├── services/
│   │   └── web_acquisition/
│   │       ├── service.py
│   │       ├── searxng_client.py
│   │       ├── crawl4ai_client.py
│   │       ├── models.py
│   │       └── errors.py
│   │
│   └── services/trailsearch/
│       └── trailsearch.py
│   │
│   ├── __init__.py
│   └── main.py
│
└── requirements.txt
```

There are also project-level:

```text
unihack/
├── .ai/context/
├── ai-service/
├── backend/          # Spring Boot
├── contracts/
├── docs/
├── frontend/
├── references/
└── .gitignore
```

---

# 9. Structural Rules for the AI Backend

The existing structure should be improved incrementally rather than rewritten immediately.

Recommended eventual structure:

```text
ai-service/
├── app/
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── errors.py
│   │   └── security.py
│   │
│   ├── db/
│   │   ├── connect.py
│   │   ├── database.py
│   │   └── repositories/
│   │
│   ├── graph/
│   │   ├── state.py
│   │   ├── builder.py
│   │   ├── router.py
│   │   └── checkpointer.py
│   │
│   ├── modules/
│   │   ├── source_discovery/
│   │   ├── web_interaction/
│   │   ├── evidence/
│   │   ├── parsing/
│   │   ├── extraction/
│   │   ├── gap_detection/
│   │   ├── enrichment/
│   │   ├── validation/
│   │   ├── conflict/
│   │   ├── resolution/
│   │   ├── knowledge_graph/
│   │   └── reporting/
│   │
│   ├── services/
│   │   ├── web_acquisition/
│   │   ├── trailsearch/
│   │   ├── storage/
│   │   ├── embeddings/
│   │   ├── llm/
│   │   ├── redis/
│   │   ├── langfuse/
│   │   └── neo4j/
│   │
│   ├── repositories/
│   │   ├── product.py
│   │   ├── evidence.py
│   │   ├── document.py
│   │   └── ...
│   │
│   ├── schemas/
│   ├── routes/
│   └── main.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
│
├── .env.example
├── requirements.txt
└── README.md
```

Do not perform a large directory migration during the first implementation day. Move files only when there is a concrete benefit.

---

# 10. Database / Supabase Strategy

## 10.1 Supabase PostgreSQL is the durable relational store

The Python AI backend must connect to the same Supabase PostgreSQL database used by the project.

The database is responsible for durable structured records such as:

- Projects
- Jobs
- Products
- Organizations
- Product attributes
- Sources
- Documents
- Evidence
- Conflicts
- Reports
- Validation information
- Other schema-defined entities

The exact existing schema is the source of truth.

Do not invent a parallel AI database.

## 10.2 Connection recommendation

For the long-running Python backend, prefer a proper PostgreSQL connection layer using the project's chosen SQLAlchemy/async PostgreSQL approach when transactional database work is required.

Supabase's direct PostgreSQL connection is appropriate for long-lived backend services; Supabase also provides a Python client/Data API when that interface is specifically useful.

Use a repository layer so agents never contain raw SQL or database-client code.

```text
Agent
  |
  v
Service
  |
  v
Repository
  |
  v
Supabase PostgreSQL
```

## 10.3 Storage abstraction

Raw files should not be stored inside PostgreSQL.

Use:

```text
PostgreSQL -> metadata
S3 -> raw evidence/files
```

If AWS S3 is not available during local development, use an S3-compatible local/mock implementation behind the same storage interface.

---

# 11. Existing Schema Concepts

The current project schema layer contains models/schemas for:

- `base`
- `conflict`
- `document`
- `enums`
- `evidence`
- `job`
- `organization`
- `product_attribute`
- `product`
- `project`
- `report`
- `source`

These concepts align directly with the architecture.

Important rule:

> Before implementing persistence for a module, inspect the actual database schema/migrations/contracts and map the module to existing fields. Never assume column names or relationships from memory.

---

# 12. LangGraph State Design

Create one strongly typed state object for the complete pipeline.

Conceptual state:

```python
class ProductIntelligenceState:
    run_id: str
    thread_id: str
    project_id: str | None
    job_id: str | None
    product_id: str | None

    input: ProductInput

    discovered_sources: list[SourceCandidate]
    selected_sources: list[SourceCandidate]

    web_pages: list[WebPage]
    evidence_items: list[EvidenceItem]
    documents: list[Document]

    parsed_content: list[ParsedDocument]
    extracted_attributes: list[ExtractedAttribute]

    missing_fields: list[str]
    candidate_values: list[CandidateValue]

    enriched_values: list[CandidateValue]

    validation_results: list[ValidationResult]
    conflicts: list[Conflict]
    resolved_values: list[ResolvedValue]

    graph_entities: list[GraphEntity]
    graph_relationships: list[GraphRelationship]

    final_record: FinalProductRecord | None

    errors: list[PipelineError]
    warnings: list[str]

    current_stage: str
    status: str
```

The exact implementation should use Pydantic/dataclasses/TypedDict according to the chosen LangGraph pattern.

Keep the state serializable.

Do not store huge binary files in graph state.

Store object references/IDs/URLs instead.

---

# 13. Stage-by-Stage Responsibilities

## Stage 0 — Input Validation

Input:

```text
product_name
company/brand
optional category
optional SKU/model
optional manufacturer hint
```

Responsibilities:

- Validate input
- Normalize whitespace
- Normalize identifiers
- Create/find job
- Create graph thread
- Persist initial job state
- Generate run metadata

Output:

```text
validated input
job_id
thread_id
```

---

# 14. Stage 1 — Source Discovery Agent

Location:

```text
app/modules/source_discovery/
```

Responsibilities:

1. Build search queries.
2. Search the web through SearXNG (via TrailSearch).
3. Identify likely manufacturer.
4. Identify official website.
5. Identify likely product page.
6. Score source candidates.
7. Save source candidates.

The agent should NOT scrape everything.

It should produce:

```text
manufacturer_url
product_url
confidence
source candidates
```

Test cases:

- Known product
- Product with ambiguous name
- Product with manufacturer hint
- Product with no manufacturer hint
- No useful results
- Duplicate results

Exit criterion:

> Given product name + company, the module reliably returns ranked source candidates with URLs and confidence.

---

# 15. Stage 2 — Web Interaction Agent

Location:

```text
app/modules/web_interaction/
```

Responsibilities:

- Open selected product page
- Follow relevant links
- Discover technical documents
- Handle dynamic content
- Extract raw product details
- Identify downloadable files
- Preserve source URLs

SearXNG is the web search boundary and Crawl4AI is the browser/scraping
boundary.

Do not put web acquisition calls directly inside LangGraph node functions. Use:

```text
LangGraph node
   |
   v
web interaction service
   |
   v
WebAcquisitionService
   |
   v
SearXNG client / Crawl4AI client
```

Test:

- Static page
- JS-heavy page
- Product variant page
- Page containing PDF links
- Failed page
- Timeout
- Rate limit

Exit criterion:

> A selected source can be interacted with and relevant product/document URLs are returned.

---

# 16. Stage 3 — Evidence Acquisition

Location:

```text
app/modules/evidence/
```

Current structure already contains:

```text
web_Interaction/stream_to_s3.py
```

Responsibilities:

- Download/stream files
- Store raw documents/images in S3
- Store metadata in PostgreSQL
- Preserve original URL
- Preserve content type
- Calculate file hash
- Avoid duplicate evidence
- Record acquisition timestamp

Recommended metadata:

```text
source_url
storage_key
content_type
sha256
size
acquired_at
source_id
document_id
```

Do not put the raw PDF/image into Redis or LangGraph state.

Exit criterion:

> A discovered PDF/image/HTML artifact can be durably stored and referenced from the relational database.

---

# 17. Stage 4 — Document & Web Parsing

Current files:

```text
parsing/parsers/PyMuPDF.py
parsing/parsers/PaddleOCR.py
parsing/parsers/Docling.py
parsing/rag/chunking.py
parsing/rag/embedding.py
parsing/parsing.py
```

Responsibilities:

### PDF

- Text extraction
- Table extraction
- Page boundaries
- Metadata

### OCR

Use PaddleOCR for scanned documents when text extraction is insufficient.

### Docling

Use for structured document parsing where it improves table/layout understanding.

### HTML

Parse scraped/crawled markdown/HTML.

### Image

Extract metadata and OCR where required.

Output:

```text
ParsedDocument
    text
    pages
    tables
    images
    source spans
```

Important:

Parsing must preserve source location.

Example:

```text
page=4
section="Electrical Characteristics"
span="..."
```

Exit criterion:

> A real manufacturer PDF and web page can be converted into structured content while preserving provenance.

---

# 18. Stage 5 — Extraction Agent

Current files:

```text
extraction/
├── agent.py
├── graph.py
├── pint.py
└── spaCy.py
```

Responsibilities:

- LLM structured extraction
- NER
- Rule extraction
- Unit normalization
- Product attribute mapping
- Citation/source-span association

Use:

- LLM for semantic/schema extraction
- spaCy for entity support
- Pint for units
- deterministic rules for high-confidence transformations

Never let the LLM freely invent the final schema.

Use structured output/Pydantic validation.

Example pipeline:

```text
Parsed text
    |
    +--> spaCy entities
    |
    +--> deterministic rules
    |
    +--> LLM extraction
    |
    v
Candidate attributes
    |
    v
Normalization
    |
    v
Evidence-linked attributes
```

Exit criterion:

> The extraction module can extract a representative set of attributes from a real product document and attach evidence/source spans.

---

# 19. Stage 6 — Gap Detection

Current:

```text
gap_detection/
├── agent.py
├── graph.py
└── rag/
    └── embedding.py
```

Responsibilities:

Compare:

```text
Required Product Schema
        vs
Extracted Attributes
```

Detect:

- Missing fields
- Partially populated fields
- Conflicting fields
- Low-confidence fields
- Fields needing enrichment

Output:

```text
missing_fields
conflicting_fields
enrichment_queue
```

Important:

Gap detection should be primarily deterministic.

LLM may help classify ambiguous cases, but the schema comparison should not depend entirely on an LLM.

Exit criterion:

> Given a partial record, the module produces a deterministic enrichment queue.

---

# 20. Stage 7 — Enrichment Agent

Responsibilities:

- Generate targeted search queries
- Search additional sources
- Retrieve candidate evidence
- RAG over existing documents
- Extract candidate missing values
- Attach provenance

Search hierarchy:

```text
Existing evidence
       |
       v
Manufacturer documentation
       |
       v
Official manufacturer site
       |
       v
Trusted distributor/technical source
       |
       v
General web search
```

Do not treat all sources as equally trustworthy.

Source ranking should be explicit.

Output:

```text
candidate values
source
evidence
confidence
```

Exit criterion:

> At least one missing attribute can be enriched using additional evidence and stored with provenance.

---

# 21. Stage 8 — Validation Layer

Current:

```text
validation/
├── agent.py
└── graph.py
```

Responsibilities:

- Unit validation
- Range validation
- Type validation
- Schema compatibility
- Manufacturer/product compatibility
- Logical consistency
- LLM-as-a-judge only where deterministic rules are insufficient

Validation should be layered:

```text
Rule validation
      |
      v
Schema validation
      |
      v
Cross-field validation
      |
      v
LLM judge (only when needed)
```

Never use an LLM judge for checks that can be deterministic.

Exit criterion:

> Invalid values are rejected or marked appropriately with explicit validation reasons.

---

# 22. Stage 9 — Conflict Detection

Current:

```text
conflict/
├── agent.py
└── graph.py
```

Responsibilities:

Compare candidate values from multiple sources.

Example:

```text
Source A: 24 V
Source B: 28 V
Source C: 24 V
```

Output:

```text
Conflict
    field
    candidate values
    sources
    evidence
    reasons
```

Conflict detection should account for:

- Units
- Product model
- Product variant
- Publication/update date
- Source authority
- Exactness
- Context

A value from a different product variant must not automatically be treated as a conflict.

Exit criterion:

> Conflicting candidate values are explicitly represented rather than silently overwritten.

---

# 23. Stage 10 — Resolution / Human Review

Responsibilities:

- Automatically resolve high-confidence conflicts
- Route ambiguous conflicts to human review
- Store resolution reason
- Preserve rejected candidates
- Preserve reviewer/steward information where applicable

Decision model:

```text
High confidence
    -> auto resolve

Medium confidence
    -> additional evidence

Low confidence / true conflict
    -> human review
```

Human review should use LangGraph interrupt/checkpoint semantics.

The graph must be resumable after review.

Exit criterion:

> A paused run can resume from its checkpoint after a human decision.

---

# 24. Stage 11 — Knowledge Graph

Use Neo4j.

Entities:

- Product
- Product Attribute
- Organization / Manufacturer
- Source
- Document
- Evidence
- Potentially Product Variant / Model

Relationships:

```text
Product -> MANUFACTURED_BY -> Organization
Product -> HAS_ATTRIBUTE -> Attribute
Attribute -> SUPPORTED_BY -> Evidence
Evidence -> FROM_SOURCE -> Source
Source -> CONTAINS -> Document
Document -> DESCRIBES -> Product
Product -> RELATED_TO -> Product
```

The exact graph schema can evolve, but provenance must remain explicit.

Graph writes should be idempotent.

Do not create duplicate entities on retries.

Use stable IDs/keys.

Exit criterion:

> A resolved product record creates/upserts a provenance-aware graph representation.

---

# 25. Stage 12 — Explainability & Report

Responsibilities:

- Assemble final product record
- Include values
- Include confidence
- Include sources
- Include reasoning/reason codes
- Include unresolved conflicts
- Include missing fields
- Produce JSON/API representation
- Generate PDF report later if required

The final record should answer:

```text
What is the value?
Where did it come from?
Why was it accepted?
How confident are we?
Were there conflicts?
What evidence supports it?
```

Exit criterion:

> Frontend/API receives an explainable product intelligence response.

---

# 26. API Design

Initial endpoints should remain small.

## Health

```text
GET /health
```

## Start product intelligence job

Conceptual:

```text
POST /api/v1/intelligence/run
```

Input:

```json
{
  "product_name": "...",
  "company": "...",
  "category": "...",
  "model": "...",
  "manufacturer_hint": "..."
}
```

Return immediately:

```json
{
  "job_id": "...",
  "thread_id": "...",
  "status": "queued"
}
```

## Job status

```text
GET /api/v1/intelligence/jobs/{job_id}
```

## Resume

```text
POST /api/v1/intelligence/jobs/{job_id}/resume
```

## Human review

Conceptually:

```text
GET /api/v1/intelligence/jobs/{job_id}/review
POST /api/v1/intelligence/jobs/{job_id}/review
```

Exact endpoints must be aligned with frontend/backend contracts before implementation.

---

# 27. Spring Boot Integration

The overall project contains:

```text
Next.js
    |
    v
Spring Boot
    |
    +---- application/business authorization
    |
    v
Python AI Service
    |
    +---- LangGraph
    +---- SearXNG/Crawl4AI (web acquisition)
    +---- Langfuse
    +---- Redis
    +---- Supabase
    +---- Neo4j
    +---- Vector Store
    +---- S3
```

Do not bypass the application's security architecture unnecessarily.

The Spring Boot backend remains the main application/backend boundary if that is already the project contract.

The Python AI service should expose a clean internal API.

Use service-to-service authentication for production.

---

# 28. LLM Strategy

## Development assistant

OpenCode CLI is a development tool.

It is NOT part of the runtime architecture.

Its responsibility:

- Write code
- Refactor
- Run tests
- Inspect repository
- Implement tasks from this context file
- Follow the implementation plan

## Runtime LLM

The application should have an LLM abstraction:

```text
app/services/llm/
    client.py
    factory.py
    prompts/
```

This prevents every agent from hardcoding a specific provider.

Recommended configuration:

```text
LLM_PROVIDER=...
LLM_MODEL=...
```

The current intended coding-assistant model is DeepSeek V4 Flash.

Do not hardcode a guessed OpenCode model ID. OpenCode supports configured providers and model identifiers in `provider/model` format; the exact available model can be checked using the current model listing.

DeepSeek V4 Flash is currently a real model in the V4 family, but provider/model identifiers can change, so verify the exact identifier at implementation time.

---

# 29. Prompt Management

Prompts should NOT be scattered throughout agent files.

Use:

```text
app/services/llm/prompts/
    source_discovery.md
    extraction.md
    enrichment.md
    validation.md
    conflict_resolution.md
```

Eventually, prompts can be managed/versioned through Langfuse.

Every important LLM call should have:

```text
prompt_name
prompt_version
model
temperature
structured_output_schema
```

This makes experiments reproducible.

---

# 30. Testing Strategy

Every module follows:

```text
Implement
   |
   v
Unit test
   |
   v
Integration test
   |
   v
LangGraph test
   |
   v
Real-service smoke test
   |
   v
Mark complete
```

Do NOT implement the entire backend and test only at the end.

## Unit tests

Test:

- Pure transformations
- Parsers
- Unit conversion
- Validation
- Conflict scoring
- Query generation
- State routing

## Integration tests

Test:

- Supabase
- Redis
- SearXNG/Crawl4AI (web acquisition)
- S3
- Neo4j
- Langfuse

## E2E test

At least one complete product flow:

```text
Input
 -> Search
 -> Source selection
 -> Scrape
 -> Evidence
 -> Parse
 -> Extract
 -> Gap
 -> Enrich
 -> Validate
 -> Conflict
 -> Resolve
 -> Graph
 -> Report
```

---

# 31. Seven-Day Implementation Plan

## DAY 1 — Foundation + Persistence + Observability

### Goal

Make the Python AI service structurally runnable and establish all infrastructure boundaries before building agents.

### Step 1 — Environment

Set:

```text
PYTHON_VERSION
SUPABASE_URL
SUPABASE_DB_URL / DATABASE_URL
REDIS_URL
SEARXNG_URL
CRAWL4AI_URL
LANGFUSE_PUBLIC_KEY
LANGFUSE_SECRET_KEY
LANGFUSE_BASE_URL
NEO4J_URI
NEO4J_USERNAME
NEO4J_PASSWORD
S3_ENDPOINT
S3_BUCKET
S3_ACCESS_KEY
S3_SECRET_KEY
LLM_PROVIDER
LLM_MODEL
```

Never commit `.env`.

Create:

```text
.env.example
```

### Step 2 — FastAPI

Verify:

```text
GET /health
```

### Step 3 — Supabase

Implement:

- connection
- repository base
- transaction/error handling
- schema verification

Test:

```text
Python -> Supabase PostgreSQL -> query -> response
```

### Step 4 — Redis

Implement:

- Redis client
- connection health check
- LangGraph Redis checkpointer
- LangGraph store if required

Test:

```text
Graph -> checkpoint -> process interruption -> resume
```

### Step 5 — Langfuse

Implement tracing wrapper/configuration.

Test:

```text
FastAPI request
 -> LangGraph
 -> test node
 -> Langfuse trace
```

### Day 1 exit criteria

- FastAPI works
- Supabase connection works
- Redis works
- LangGraph checkpoint works
- Langfuse receives a trace
- `.env.example` exists
- No secrets committed

---

# DAY 2 — Source Discovery + Web Interaction

## Step 1 — Web acquisition boundary

Implement:

```text
services/web_acquisition/searxng_client.py
services/web_acquisition/crawl4ai_client.py
services/web_acquisition/service.py
services/trailsearch/trailsearch.py
```

Create typed result models.

## Step 2 — Source Discovery

Implement:

```text
source_discovery/agent.py
source_discovery/graph.py
```

Flow:

```text
input
 -> query builder
 -> SearXNG search (via TrailSearch)
 -> source ranking
 -> source persistence
```

## Step 3 — Tests

Test:

- Web acquisition mock
- Search results
- Ranking
- Duplicate URLs
- Empty results
- API failure

## Step 4 — Web Interaction

Implement:

```text
web_interaction/agent.py
web_interaction/graph.py
```

Test:

- product page
- document links
- dynamic page
- failure

### Day 2 exit criteria

A product can be given to the system and the system returns ranked source/product/document URLs.

---

# DAY 3 — Evidence Acquisition + Parsing

## Step 1 — S3 storage abstraction

Implement:

```text
StorageService
    put()
    get()
    exists()
    metadata()
```

## Step 2 — Evidence acquisition

Connect scraped/crawled document URLs to S3.

Persist metadata to Supabase.

## Step 3 — Parsing

Implement and stabilize:

```text
PyMuPDF
PaddleOCR
Docling
HTML/Markdown parser
```

## Step 4 — Source spans

Ensure parsed output contains:

```text
document_id
page
section
text
span
```

## Step 5 — Tests

Use a small fixture set:

- normal PDF
- scanned PDF
- HTML product page
- image

### Day 3 exit criteria

A real document can be acquired, stored, parsed, and returned with source locations.

---

# DAY 4 — Extraction + Gap Detection

## Step 1 — Extraction

Implement:

```text
LLM extraction
spaCy
Pint
deterministic rules
```

## Step 2 — Structured output

Every LLM extraction must conform to the project's Pydantic schema.

## Step 3 — Persistence

Persist extracted candidate values and evidence relationships.

## Step 4 — Gap detection

Compare extracted attributes with required schema.

## Step 5 — Tests

Test:

- correct extraction
- invalid extraction
- unit normalization
- missing field
- partial field
- duplicate field

### Day 4 exit criteria

A parsed product document becomes a partially populated, evidence-linked product record and an explicit enrichment queue.

---

# DAY 5 — Enrichment + Validation

## Step 1 — RAG

Implement:

```text
chunking
embedding
vector storage abstraction
retrieval
```

Do not tightly couple RAG to one vector provider.

## Step 2 — Enrichment agent

Flow:

```text
missing field
 -> query generation
 -> SearXNG search (via TrailSearch)
 -> retrieve evidence
 -> extraction
 -> candidate value
```

## Step 3 — Validation

Implement:

- units
- ranges
- types
- schema
- cross-field checks

## Step 4 — Tests

Test enrichment and validation independently.

### Day 5 exit criteria

Missing fields can be enriched and candidate values can be validated.

---

# DAY 6 — Conflict + Resolution + Human Review

## Step 1 — Conflict detection

Compare values across sources.

## Step 2 — Conflict scoring

Use:

```text
source authority
product match
variant match
date
evidence quality
validation
agreement count
```

## Step 3 — Resolution

Implement:

```text
high confidence -> automatic
ambiguous -> review
```

## Step 4 — Human interrupt

Use LangGraph interrupt/checkpoint mechanism.

Test:

```text
graph starts
 -> conflict
 -> interrupt
 -> process stops
 -> reviewer submits decision
 -> graph resumes
```

## Step 5 — Failure recovery

Kill/restart the worker during execution and verify resume.

### Day 6 exit criteria

The pipeline can survive interruption and can pause/resume human review.

---

# DAY 7 — Knowledge Graph + Reporting + E2E Integration

## Step 1 — Neo4j

Implement:

```text
product upsert
organization upsert
attribute upsert
source upsert
document upsert
evidence relationship
provenance relationships
```

## Step 2 — Reporting

Build final explainable JSON.

PDF can be implemented after JSON if time is limited.

## Step 3 — Final LangGraph

Connect every graph stage:

```text
input
 -> discovery
 -> interaction
 -> acquisition
 -> parsing
 -> extraction
 -> gap
 -> enrichment
 -> validation
 -> conflict
 -> resolution
 -> graph
 -> report
```

## Step 4 — Langfuse verification

Verify traces for every stage.

## Step 5 — End-to-end test

Use one known product and run the entire system.

## Step 6 — Frontend/Spring Boot integration

Connect:

```text
Spring Boot
 -> Python AI service
 -> job
 -> status
 -> final record
```

### Day 7 exit criteria

One complete product intelligence run works end-to-end.

---

# 32. Daily Development Rule

Every day follows:

```text
1. Read this context
2. Inspect current repository
3. Inspect actual schema/contracts
4. Implement ONE bounded module
5. Run unit tests
6. Run integration test
7. Fix errors
8. Verify Langfuse trace
9. Verify persistence
10. Commit
11. Only then move to next module
```

Do not implement five agents at once.

---

# 33. Recommended Implementation Order Inside Each Module

For every agent:

```text
1. Schema
2. Service/client
3. Pure business logic
4. Agent/node
5. Graph wrapper
6. Persistence
7. Langfuse instrumentation
8. Unit tests
9. Integration tests
10. Failure/retry handling
11. End-to-end test
```

Example for Source Discovery:

```text
SourceCandidate schema
        |
WebAcquisitionService (SearXNG/Crawl4AI)
        |
query builder
        |
ranking logic
        |
source discovery node
        |
LangGraph graph
        |
Supabase repository
        |
Langfuse
        |
tests
```

---

# 34. Error Handling

Every external service can fail.

Handle:

- timeout
- rate limit
- invalid response
- network error
- malformed document
- LLM failure
- parser failure
- database failure
- Redis failure
- Neo4j failure
- S3 failure

Classify errors:

```text
Transient
Permanent
Data-quality
Configuration
Authentication
```

Retry only transient failures.

Use bounded exponential backoff.

Never blindly retry:

- invalid API keys
- invalid schema
- malformed user input
- permanent 4xx errors

---

# 35. Idempotency

Every stage should be safe to retry.

Examples:

### Evidence

Use:

```text
sha256(content)
```

to avoid duplicate storage.

### Source

Normalize URLs before inserting.

### Neo4j

Use stable IDs/keys and `MERGE`.

### Product attributes

Do not blindly overwrite.

Create candidate/evidence-aware updates.

### Jobs

Use:

```text
job_id
thread_id
run_id
```

to identify execution.

---

# 36. Observability Requirements

Each node must expose:

```text
started_at
completed_at
duration
status
error
retry_count
```

LLM calls additionally:

```text
model
prompt version
input tokens
output tokens
cost
```

External tools:

```text
provider
operation
request ID if available
URL/domain where appropriate
latency
status
```

Never log secrets.

Never log full sensitive credentials.

Avoid logging massive raw documents.

---

# 37. Security Rules

Secrets:

- `.env`
- secret manager in production

Never:

- hardcode API keys
- commit secrets
- expose database passwords
- expose web acquisition/searxng/crawl4ai secrets
- expose Langfuse secret key
- expose Neo4j password

Use least privilege.

Production service-to-service communication should be authenticated.

---

# 38. Additional Architecture Recommendations

## 38.1 Add a storage abstraction

Recommended:

```text
StorageService
```

instead of coupling agents directly to boto3.

## 38.2 Add a repository layer

Agents should never contain database CRUD.

Use:

```text
ProductRepository
EvidenceRepository
DocumentRepository
SourceRepository
JobRepository
ConflictRepository
ReportRepository
```

## 38.3 Add an LLM provider abstraction

Avoid:

```python
ChatOpenAI(...)
```

inside every agent.

Use:

```text
LLMFactory
```

## 38.4 Add a source authority policy

Example:

```text
Manufacturer official documentation
    >
Manufacturer product page
    >
Certified distributor
    >
Technical database
    >
General web source
```

The exact ranking should be configurable.

## 38.5 Add schema versioning

Product schemas evolve.

Store a schema version with extraction/report outputs where appropriate.

## 38.6 Add evaluation datasets

Create a small gold dataset:

```text
5-20 products
known attributes
known sources
expected values
```

Use it for regression testing.

Langfuse can be used for evaluation/score tracking.

## 38.7 Do NOT add Celery initially

LangGraph already handles graph execution and persistence.

Adding Celery, Kafka, Temporal, or another orchestration system during the first week would increase complexity.

Only add a separate queue if actual workload requirements prove it necessary.

## 38.8 Do NOT make every node an autonomous LLM agent

Prefer:

```text
deterministic code first
LLM where reasoning is required
```

This reduces cost, latency, and unpredictable behavior.

---

# 39. MVP vs Later Enhancements

## Must complete in one week

- FastAPI
- Supabase
- Redis
- LangGraph
- Langfuse
- SearXNG/Crawl4AI (web acquisition)
- Source discovery
- Web interaction
- Evidence acquisition
- Parsing
- Extraction
- Gap detection
- Enrichment
- Validation
- Conflict detection
- Resolution
- Neo4j basic graph
- Explainable JSON
- One E2E pipeline
- Checkpoint/resume
- Basic tests

## Can be improved later

- Advanced PDF report rendering
- Complex analytics/OLAP
- Advanced graph analytics
- Large-scale distributed workers
- Multiple vector databases
- Sophisticated ranking models
- Active-learning source ranking
- Automated evaluation at scale
- Advanced dashboard analytics
- Full human review UI
- Multi-tenant isolation
- Fine-grained RBAC
- Production autoscaling

---

# 40. Definition of Done

The AI backend is considered complete for the first milestone only when:

- [ ] FastAPI starts successfully
- [ ] Supabase connection works
- [ ] Existing schema is respected
- [ ] Redis connection works
- [ ] LangGraph checkpointer works
- [ ] Interrupted graph can resume
- [ ] Langfuse traces are visible
- [ ] SearXNG search works
- [ ] Crawl4AI scrape/interaction works
- [ ] Evidence can be stored
- [ ] PDF parsing works
- [ ] OCR fallback works
- [ ] HTML parsing works
- [ ] Extraction produces structured candidates
- [ ] Candidates have provenance
- [ ] Gap detection works
- [ ] Enrichment works
- [ ] Validation works
- [ ] Conflicts are represented
- [ ] Human review/resume works
- [ ] Neo4j upsert works
- [ ] Final explainable JSON is produced
- [ ] At least one full E2E product run passes
- [ ] Unit/integration tests cover critical logic
- [ ] No secrets are committed

---

# 41. OpenCode CLI Instructions

OpenCode is the coding assistant for this project.

When starting a new session, provide this file as context.

OpenCode must follow these rules:

1. Read this document before making architectural changes.
2. Inspect the existing repository before editing files.
3. Inspect existing schemas/contracts before creating database code.
4. Never invent database columns.
5. Never replace the architecture without explicit approval.
6. Do not skip the implementation order.
7. Implement one bounded task at a time.
8. Run tests after each bounded task.
9. Do not mark a task complete without verification.
10. Preserve existing working functionality.
11. Prefer small changes over large rewrites.
12. Do not introduce unnecessary dependencies.
13. Do not add Celery/Kafka/Temporal/etc. unless explicitly approved.
14. Keep external integrations behind service abstractions.
15. Keep persistence behind repositories.
16. Keep LLM calls behind the LLM abstraction.
17. Keep graph state serializable.
18. Never store raw large files inside LangGraph state.
19. Store evidence in object storage and references in graph state.
20. Use Langfuse tracing for LLM/agent operations.
21. Use Redis for checkpoint/session infrastructure, not as the durable business database.
22. Use Supabase PostgreSQL for durable relational data.
23. Use Neo4j for graph relationships/provenance.
24. Preserve source citations for extracted values.
25. Never silently overwrite conflicting evidence.
26. Prefer deterministic validation before LLM judgment.
27. Retry only transient failures.
28. Make graph nodes idempotent wherever possible.
29. Never commit secrets.
30. If an architectural ambiguity appears, stop and explain the ambiguity instead of guessing.

---

# 42. OpenCode Task Prompt Pattern

When asking OpenCode to implement the next step, use:

```text
Read .ai/context/AI_BACKEND_MASTER_CONTEXT.md first.

We are currently on:
DAY X
STAGE: <stage>

Implement ONLY:
<specific task>

Before coding:
1. Inspect the existing repository.
2. Inspect the relevant schemas/contracts.
3. Explain the files you will modify.
4. Do not change unrelated modules.

After coding:
1. Run the relevant tests.
2. Run lint/type checks if configured.
3. Verify integration behavior.
4. Report files changed.
5. Report tests executed and results.
6. Report any remaining issue.

Do not proceed to the next stage.
```

---

# 43. Change Management Rule

If architecture changes:

1. Update this master context file.
2. Record why the change was made.
3. Update the implementation plan.
4. Update affected contracts.
5. Update tests.
6. Tell the next AI assistant about the change.

Do not let the repository and context document drift apart.

## Change Log

- **Web acquisition boundary (Firecrawl → SearXNG + Crawl4AI):** The
  credit-based Firecrawl cloud service (API key, rate limits, cost per
  request) was replaced with two self-hosted services — SearXNG for web
  search (JSON API, no API key) and Crawl4AI for scraping/browser
  interaction (Chromium/Playwright lives inside the service container).
  A provider-independent ``WebAcquisitionService`` boundary (plus the
  in-repo ``TrailSearch`` orchestration library) keeps LangGraph nodes
  decoupled from both providers. All firecrawl references were removed
  from ``app/``, config/env/requirements, and the ``firecrawl`` package
  was deleted. ``docker-compose.yml`` (project root) runs SearXNG +
  Crawl4AI. New env vars: ``SEARXNG_URL``, ``SEARXNG_TIMEOUT``,
  ``CRAWL4AI_URL``, ``CRAWL4AI_TIMEOUT``. Old ``FIRECRAWL_*`` vars are
  retired. Error taxonomy preserved (systemic vs transient) so
  downstream error-handling semantics are unchanged; infrastructure
  failures are never converted into successful empty results.

---

# 44. Current Project Status

At the time this document was created:

### Existing overall project

- Next.js frontend exists/planned.
- Spring Boot backend exists and is being connected to Supabase.
- Supabase PostgreSQL connection for Spring Boot has already been established.
- Python `ai-service` structure exists.
- AI service already has initial module folders/files for the major pipeline stages.
- Web acquisition service files (SearXNG/Crawl4AI/TrailSearch) already exist.
- Parsing components already exist.
- Schema files already exist.
- Health route exists.

### Immediate AI backend goal

Do NOT start by implementing all agents.

First establish:

```text
AI Service Foundation
   |
   +-- Supabase
   +-- Redis
   +-- LangGraph
   +-- Langfuse
   +-- configuration
   +-- error handling
   +-- logging
   +-- tests
```

Then implement the agents sequentially.

---

# 45. Immediate Next Task

The first implementation task should be:

## AI Backend Foundation

Implement and verify:

```text
1. FastAPI configuration
2. Environment configuration
3. Supabase PostgreSQL connection
4. Redis connection
5. LangGraph state definition
6. Redis LangGraph checkpointer
7. Basic test graph
8. Langfuse integration
9. Health/readiness checks
10. Unit/integration tests
```

Do NOT implement Source Discovery yet.

After this foundation passes, move to:

```text
Source Discovery
    -> test
Web Interaction
    -> test
Evidence Acquisition
    -> test
Parsing
    -> test
Extraction
    -> test
Gap Detection
    -> test
Enrichment
    -> test
Validation
    -> test
Conflict Detection
    -> test
Resolution/Human Review
    -> test
Knowledge Graph
    -> test
Reporting
    -> test
Full E2E
```

This is the intended one-week execution sequence.

---

# 46. Official Technical References

Use current official documentation when implementing integrations.

- LangGraph persistence:
  https://docs.langchain.com/oss/python/langgraph/persistence

- LangGraph memory/Redis:
  https://docs.langchain.com/oss/python/langgraph/add-memory

- LangGraph checkpointer integrations:
  https://docs.langchain.com/oss/python/integrations/checkpointers

- Langfuse LangGraph integration:
  https://langfuse.com/guides/cookbook/integration_langgraph

- Langfuse LangChain/LangGraph integration:
  https://langfuse.com/integrations/frameworks/langchain

- SearXNG JSON API:
  https://docs.searxng.org/dev/search_api.html

- Crawl4AI server:
  https://github.com/unclecode/crawl4ai

- Supabase Python:
  https://supabase.com/docs/reference/python/introduction

- Supabase PostgreSQL connection:
  https://supabase.com/docs/guides/database/connecting-to-postgres

- OpenCode providers:
  https://opencode.ai/docs/providers

- OpenCode models:
  https://opencode.ai/docs/models

---

# 47. Final Architectural Summary

The final system should behave like this:

```text
                    ┌───────────────────────────┐
                    │       User / Frontend     │
                    └─────────────┬─────────────┘
                                  |
                                  v
                    ┌───────────────────────────┐
                    │       Spring Boot         │
                    │ Auth / Application API    │
                    └─────────────┬─────────────┘
                                  |
                                  v
                    ┌───────────────────────────┐
                    │        FastAPI AI         │
                    └─────────────┬─────────────┘
                                  |
                                  v
                    ┌───────────────────────────┐
                    │       LangGraph            │
                    │ Stateful Orchestration     │
                    └─────────────┬─────────────┘
                                  |
       ┌──────────────────────────┼─────────────────────────┐
       |                          |                         |
       v                          v                         v
   SearXNG/Crawl4AI           LLM Layer                 Parsers
       |                          |                         |
       |                      Langfuse                     |
       |                          |                         |
       └──────────────┬───────────┴─────────────┬───────────┘
                      |                         |
                      v                         v
                  Redis                    Evidence/S3
             Checkpoints/Memory             Raw Files
                      |
                      v
               Supabase PostgreSQL
                 Durable Data
                      |
             ┌────────┴────────┐
             v                 v
          Neo4j             Vector Store
       Knowledge Graph       RAG/Search
             |                 |
             └────────┬────────┘
                      v
             Explainable Record
                      |
                      v
               API / Dashboard
```

The key principle is:

> **LangGraph orchestrates. SearXNG/Crawl4AI acquire. Parsers structure. LLMs extract/reason. Deterministic rules validate. Redis persists execution state. Supabase stores durable relational data. S3 stores raw evidence. Neo4j stores relationships/provenance. Vector storage supports retrieval. Langfuse observes and evaluates everything.**

---

# 48. Non-Negotiable Rules

1. Evidence before claims.
2. Provenance before final values.
3. Deterministic logic before LLM reasoning.
4. Checkpoint every meaningful graph stage.
5. Redis is not the durable business database.
6. Supabase is the durable relational source of truth.
7. S3 is for raw evidence.
8. Neo4j is for graph relationships.
9. Langfuse observes the AI pipeline.
10. SearXNG + Crawl4AI are the web acquisition boundary.
11. Agents must be testable independently.
12. Every stage must be resumable/retry-safe where possible.
13. Conflicts must never be silently discarded.
14. Do not invent schema fields.
15. Do not rewrite working architecture without approval.
16. Do not implement everything at once.
17. Follow the seven-day sequence.
18. Finish and verify one module before moving to the next.
19. Keep the AI backend independently deployable.
20. Keep this document synchronized with the actual architecture.
