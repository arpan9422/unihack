# PRISM — Antigravity Context Pack

This folder is the working context pack for an AI coding IDE (for example, Antigravity) working on the UniHack project **PRISM — AI Product Intelligence Copilot**.

## How to use this pack

Load these Markdown files as project-level context before asking the AI IDE to implement features.

Recommended order:
1. `01_PROJECT_CONTEXT.md`
2. `02_TEAM_AND_PERSON_3_SCOPE.md`
3. `03_SYSTEM_ARCHITECTURE.md`
4. `04_DATA_AND_GROUND_TRUTH.md`
5. `05_OUTPUT_CONTRACT_AND_PRODUCT_INTELLIGENCE.md`
6. `06_EVALUATION_AND_QUALITY_GATES.md`
7. `07_IMPLEMENTATION_PLAN_PERSON_3.md`
8. `08_AI_IDE_ENGINEERING_RULES.md`

Also keep the original reference files available in the project. This Markdown pack is a distilled engineering context; it does **not** replace the source datasets, content guidelines, LOVs, UOM files, or the official vision document.

## Important ownership boundary

The user is **Person 3**.

Person 3 should own:
- dataset profiling and understanding
- ground-truth regression cases
- evaluator and metrics
- golden records / expected outputs
- field-level quality scoring
- Product Intelligence output contract/schema
- validation/evaluation rules that can be consumed by the rest of the system
- integration contracts between AI processing and the main application

Person 3 should NOT duplicate:
- Person 1's Spring Boot/main backend, database, upload/API plumbing, or general application backend
- Person 2's extraction/RAG/research/LLM retrieval work
- frontend work for now

## Source hierarchy

When there is a conflict:
1. Official Unilog reference files / content guidelines
2. Ground-truth Input-vs-Delivery dataset
3. Official PRISM vision document
4. Team decisions recorded in this pack
5. General engineering assumptions

Never invent product attribute values just to make a test pass.
