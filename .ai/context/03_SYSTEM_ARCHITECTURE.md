# PRISM — System Architecture Context

## Logical architecture

```text
                ┌──────────────────────┐
                │ PDF / URL / Raw Data  │
                └──────────┬───────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │ Intelligent Ingestion│
                └──────────┬───────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │ Extraction Agent     │
                └──────────┬───────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │ Gap Detection        │
                └──────────┬───────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │ Research / RAG Agent │
                └──────────┬───────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │ Validation Agent     │
                └──────────┬───────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │ Explainability       │
                └──────────┬───────────┘
                           │
                           ▼
                ┌──────────────────────┐
                │ Product Intelligence │
                │ Engine               │
                └──────────┬───────────┘
                           │
                 ┌─────────┴─────────┐
                 ▼                   ▼
          Main Backend/API      Dashboard/Report
```

## Team implementation boundary

### Main backend
Spring Boot.

Likely responsibilities:
- application APIs
- persistence
- orchestration/integration
- authentication if implemented
- communication with AI service

### AI service
Python.

Likely responsibilities:
- AI-specific processing
- extraction/RAG/research components
- validation/evaluation components where assigned
- structured AI responses

### Frontend
Next.js.

Current Person 3 work does not include frontend.

## Person 3's position

Person 3 sits across the boundary between AI output and application consumption:

```text
AI / RAG / Extraction
        │
        ▼
 raw candidate product
        │
        ▼
 ┌─────────────────────┐
 │ Person 3 Quality    │
 │ + Contract Layer    │
 └─────────┬───────────┘
           │
      validated,
      scored,
      explainable
      product profile
           │
           ▼
 Spring Boot / API / UI
```

The evaluator should be callable independently from the application so that quality testing does not depend on the frontend.
