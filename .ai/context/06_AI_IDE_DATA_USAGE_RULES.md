# PRISM — How Antigravity Should Use the Actual Data Pack

## What these files are

These Markdown/JSON files are compact representations generated from the actual CSVs.

They exist because the AI IDE should not be expected to ingest a 252-column spreadsheet directly.

## Source hierarchy

For exact dataset facts:
1. `05_GOLDEN_SAMPLE_20.json`
2. `02_DELIVERY_SCHEMA.md`
3. `03_INPUT_SCHEMA.md`
4. `01_ACTUAL_DATASET_OVERVIEW.md`
5. `04_OBSERVED_ATTRIBUTES_AND_UOM.md`

For official business rules, use the actual Unilog guideline/LOV documents when they are made available. Observed dataset values do NOT override official rules.

## Critical facts

- 200 products are present.
- Input has 11 columns.
- Delivery has 252 columns.
- The first 11 delivery columns exactly match the input records.
- The remaining 241 columns represent enriched/delivery output.
- The delivery schema contains up to 50 ATTRIBUTE_LABEL / ATTRIBUTE_VALUE / ATTRIBUTE_UOM groups.
- Many later attribute slots are sparse.
- Several URL/document/image fields are sparse.
- Some fields are entirely empty in this 200-row sample.
- Placeholder brand values occur frequently and should not be treated as real brands.

## Do not do

- Do not assume every 252-column field is mandatory.
- Do not invent definitions for fields from names alone.
- Do not use the 20 sample products as the entire ground truth.
- Do not turn observed values into an LOV unless the official LOV says so.
- Do not hard-code product-specific answers into validators.
- Do not claim this dataset proves a business rule that it merely happens to contain.

## Recommended next P3 use

Use these artifacts to build:
1. schema models
2. mock/fixture contracts
3. deterministic validators
4. golden regression cases
5. evaluation metrics

Later, a separate preprocessing step can generate a larger machine-readable evaluation file from all 200 rows without requiring the AI IDE to read the raw CSV.
