# ai-service/

This directory will contain the **Python AI service**.

**Owners**:
- P2 — extraction, gap detection, RAG, enrichment (`ai-service/` root modules)
- P3 — evaluation, quality scoring, contract validation (`ai-service/evaluation/`)

**Status**: Skeleton only — to be populated in Phase 1.

## Planned structure

```
ai-service/
├── main.py               # FastAPI/Flask app entry point (P2)
├── requirements.txt      # All Python dependencies
├── .env.example          # Environment variable template
├── ingestion/            # P2 — document ingestion
├── extraction/           # P2 — LLM extraction agent
├── gap_detection/        # P2 — gap detector
├── research/             # P2 — RAG/web research agent
├── enrichment/           # P2 — enrichment pipeline
├── evaluation/           # P3 — evaluation, quality, contracts
│   ├── __init__.py
│   ├── schemas.py        # Pydantic models (ProductIntelligence, etc.)
│   ├── validators.py     # Deterministic validator functions
│   ├── normalizers.py    # Value normalizers
│   ├── metrics.py        # Metric calculations
│   ├── evaluator.py      # evaluate(expected, actual) → EvaluationResult
│   ├── quality_score.py  # Product Health scoring
│   ├── config/
│   │   └── weights.yml   # Configurable score weights
│   ├── golden/           # Golden test fixtures (derived from real dataset)
│   ├── reports/          # Generated evaluation reports (gitignored)
│   └── tests/            # pytest test suite
└── tests/                # P2 unit tests
```

## Setup (Phase 1)

```bash
cd ai-service
python -m venv .venv
.venv/Scripts/activate   # Windows
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

**First deliverable**: `GET /health → 200 OK`
