# PRISM — Data and Ground Truth

## Most important rule

**Start from the 200-item Input vs Delivery Format dataset.**

The reference material explicitly identifies this as the labelled ground truth:
- Input sheet = what the model/system receives
- Delivery Format = what a correct enriched answer looks like
- The file contains the same 200 products across a very large output schema (reported as 252 columns)

This dataset should be the foundation for evaluation before attempting broad production coverage.

## Dataset observations from the reference material

Raw product data can contain:
- manufacturer part number
- product description
- multiple brand representations
- manufacturer information
- department/class/fine classification
- SKU
- abbreviated/inconsistent descriptions
- placeholder brand values

Important placeholders include:
- `-- Unbranded --`
- `-- No Unilog Brand --`
- `-- No DIB Brand --`

Treat these placeholders as empty/missing data, not real values.

## Other reference data

The reference pack includes or describes:

### Unilog content guidelines
Master rules for:
- field construction
- formulas
- character limits
- casing
- category-specific rules
- sourcing rules
- digital asset specifications

### UOM standards
Approved unit abbreviations and house-style rules.

Example principle:
- normalize variants such as `inches`, `IN.`, `inch`
- use the approved form
- keep required spacing such as `24 in`, not `24in`

### Decimal/Fraction lookup
A lookup for exact inch decimal ↔ fraction conversions.

Example:
- `0.5` → `1/2`
- `50.25 in` → `50-1/4 in`

### Manufacturer and brand list
A controlled list of approved manufacturer/brand values.

### Fittings LOV
A controlled vocabulary for fitting types, connection types and material values. It demonstrates many-to-one normalization.

### Reference document summary
An index describing the purpose of the reference files. The supplied solution guide recommends reading this index first.

## Data quality principles

1. Controlled values are not creative text.
2. Manufacturer and brand values should match approved lists exactly where the rules require it.
3. Units must use approved abbreviations.
4. Placeholders are not actual values.
5. Missing data should remain missing rather than being invented.
6. Real imperfections should be reported rather than hidden.
7. A `needs_human_review` result is preferable to fabricated data.
8. Inspect spreadsheet structure before parsing; do not assume row 1 is always a clean header.
9. Some reference sheets contain merged cells, multi-row headers, side-by-side blocks, or notes in unexpected columns.

## Evaluation dataset strategy

Start with:
- 5–10 hand-traced examples for rapid development
- 20–30 representative regression cases
- the full 200-item set for broader evaluation

Do not treat the full 1,000-item dataset as the first implementation target.

## Recommended regression categories

Create examples covering:
- straightforward exact extraction
- missing attribute
- placeholder input
- unit normalization
- decimal/fraction conversion
- approved LOV mapping
- manufacturer/brand normalization
- character-limit violation
- conflicting evidence
- unsupported value
- insufficient evidence
- provenance missing
