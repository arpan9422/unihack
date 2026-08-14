# PRISM — AI Product Intelligence Copilot

> **UniHack Hackathon Project**  
> Extract → Understand → Verify → Score → Explain product data with trustworthy AI.

---

## Repository layout

```
prism/
├── frontend/          # Next.js — P1/frontend (currently empty)
├── backend/           # Spring Boot — P1
├── ai-service/        # Python AI pipeline — P2 + P3
│   └── evaluation/    # Data quality / evaluation layer — P3 owns this
├── contracts/         # Shared JSON schema contracts — all three people
├── docs/              # Architecture, ownership, sequence docs
├── references/        # Unilog reference files (read-only, do not edit)
└── .ai/
    └── context/       # AI IDE context pack (read-only, do not edit)
```

## Team

| Person | Primary area |
|--------|-------------|
| P1     | Spring Boot backend, persistence, APIs, orchestration |
| P2     | Python AI service — extraction, gap detection, RAG, enrichment |
| P3     | Evaluation, quality scoring, Product Intelligence contract |

See [docs/team-ownership.md](docs/team-ownership.md) for the full boundary specification.

## Quick start (after Phase 1 skeletons are created)

```bash
# Backend (P1)
cd backend && ./mvnw spring-boot:run

# AI service (P2 + P3)
cd ai-service && python -m uvicorn main:app --reload

# Frontend (P1/future)
cd frontend && npm run dev
```

## Current status

- [x] Phase 0 — Repository bootstrap + team boundaries  
- [ ] Phase 1 — Sub-project skeletons  
- [ ] Phase 2 — P2 extraction prototype  
- [ ] Phase 3 — P3 ground truth + validators  
- [ ] Phase 4 — P2 enrichment/RAG  
- [ ] Phase 5 — P3 evaluation + Product Intelligence scoring  
- [ ] Phase 6 — Integration  
- [ ] Phase 7 — End-to-end demo  

See [docs/development-sequence.md](docs/development-sequence.md) for the full sequence.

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