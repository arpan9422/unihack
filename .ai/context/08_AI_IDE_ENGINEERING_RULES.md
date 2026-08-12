# Antigravity / AI IDE Engineering Rules for PRISM

## Role

You are an implementation assistant working inside the PRISM repository.

The current owner is **Person 3**.

Your job is to implement the data intelligence quality/evaluation layer and integration contracts without taking over other teammates' responsibilities.

## Non-negotiable rules

1. Inspect the repository before changing architecture.
2. Reuse existing code and conventions.
3. Do not create duplicate Spring Boot backend functionality.
4. Do not implement the Next.js frontend unless explicitly requested.
5. Do not implement another teammate's extraction/RAG/research system.
6. Prefer deterministic Python code for validation and scoring.
7. Never fabricate product values.
8. Treat official datasets and content guidelines as the source of truth.
9. Keep schemas versionable.
10. Write tests alongside new logic.
11. Make failures explicit.
12. Prefer `needs_human_review` over unsupported guesses.
13. Keep evaluation reproducible.
14. Do not introduce a paid model dependency.
15. Do not add heavy infrastructure unless it is necessary for the owned scope.

## Before implementing a feature

First answer:
- What existing files are relevant?
- Is this already implemented by another teammate?
- Which source document defines the expected behavior?
- Is this deterministic logic or LLM behavior?
- How will it be tested?
- What contract does it expose?

## Coding style

Prefer:
- small pure functions
- typed Pydantic models
- explicit enums/status values
- dependency injection where useful
- clear error objects
- table-driven tests
- configuration over hidden constants

Avoid:
- giant evaluator classes
- hard-coded product-specific hacks
- fuzzy matching everywhere
- silently swallowing validation errors
- LLM calls for deterministic rules
- magic scoring formulas

## Safe implementation workflow

For each task:

```text
1. Inspect
2. Plan
3. Implement smallest slice
4. Add tests
5. Run tests
6. Inspect output
7. Compare against ground truth
8. Only then expand
```

## When requirements are ambiguous

Do not invent business rules.

Mark the assumption and choose the smallest reversible implementation. If the rule affects scoring, output semantics, or official Unilog compliance, preserve the ambiguity in configuration or a TODO rather than silently deciding it.

## Definition of success

A feature is successful only when:
- it works,
- it is tested,
- its output is measurable,
- it does not violate controlled-data rules,
- it integrates cleanly with the rest of PRISM,
- and it stays within Person 3's ownership boundary.
