# PRISM — Project Context

## Vision

PRISM is an **AI Product Intelligence Copilot** for industrial/product commerce data.

The objective is not merely to convert documents into JSON. The system should extract, validate, enrich, explain and score product information so that enterprises can understand, verify and operationalize product data.

Core philosophy:
- Extract → Understand
- Predict → Verify
- Fill fields → Explain every field
- Hide uncertainty → Surface conflicts
- Return JSON → Deliver Product Intelligence

## Intelligence pipeline

Input
→ Intelligent Ingestion
→ Extraction Agent
→ Gap Detection
→ Research/RAG Agent
→ Validation Agent
→ Explainability Agent
→ Product Intelligence Engine
→ Dashboard + Report + API

## Agent responsibilities

| Agent | Responsibility | Output |
|---|---|---|
| Extractor | Extract structured attributes | Initial record |
| Gap Detector | Find missing fields | Enrichment queue |
| Research Agent | Retrieve trusted evidence | Candidate values |
| Validator | Rules + conflict detection | Confidence / validation result |
| Explainer | Reasoning + provenance | Traceable output |
| Coordinator | Manage workflow | Final product profile |

## Product differentiators

- Field-level provenance
- Conflict-aware AI
- Confidence per attribute
- Product DNA / Health Score
- Interactive explainability
- Commerce-ready intelligence report
- Graceful failure / no hallucinations

## Product DNA metrics

The official vision names:
- Completeness
- Verification
- Conflict
- Documentation Coverage
- Commerce Readiness
- Overall Product Health

## Demo narrative

Expected judge flow:
1. Upload PDF or URL
2. Live extraction
3. Automatic enrichment
4. Conflict visualization
5. Confidence dashboard
6. One-click intelligence report

The winning message is that PRISM is a trustworthy AI Product Intelligence Copilot, not just an AI extractor.

## Current project constraints

From the team planning context:
- Hackathon build window is approximately 7–8 days.
- No repository was initially established.
- Planned stack: Next.js frontend, Python for AI-related backend, Spring Boot for the main backend.
- Antigravity is the primary AI coding environment.
- No paid model/API access is assumed; free Gemini/Groq availability is the working constraint.
- Public demo deployment is expected.
- Frontend is intentionally out of Person 3's current scope.

Source: official PRISM vision document and project planning context.
