# PRISM — Actual Dataset Overview

These artifacts were generated from the two CSV files supplied for PRISM.

## Files

### Input dataset
- Rows: 200
- Columns: 11
- Purpose: the source/input product records available before enrichment.
- Columns are identical to the first 11 columns of the delivery dataset.

### Delivery / ground-truth dataset
- Rows: 200
- Columns: 252
- Purpose: labelled delivery output / ground truth for the same 200 products.

## Important verified fact

The first 11 columns of the delivery dataset match the input dataset exactly, row-for-row:

PART_NUMBER, Dept, Class, Fine, SKU - MY_PART_NUMBER, Mfg_Part_Num, Part_Desc, E1_Brand, Unilog_Brand, DIB_Brand, Part_Manuf

The delivery dataset adds 241 additional output columns.

## Categories represented

Departments:
{
  "Tools": 78,
  "Electrical": 77,
  "Appliances": 23,
  "Lumber and Building Materials": 12,
  "Windows and Doors": 10
}

The dataset contains products across appliances, electrical, tools, lumber/building materials, and windows/doors.

## Brand placeholder behavior observed

`E1_Brand` contains the placeholder `-- Unbranded --` for 183/200 rows.

`Unilog_Brand` is `-- No Unilog Brand --` for all 200 rows.

`DIB_Brand` contains `-- No DIB Brand --` for 134/200 rows and populated brand values for the remaining rows.

These strings should NOT automatically be treated as actual brands.

## Important interpretation

This is a labelled benchmark, not a schema that should be blindly copied into an application database.

Use it to:
- understand expected output structure
- create regression fixtures
- evaluate extraction/enrichment quality
- identify normalization patterns
- identify common attribute labels and units

Do not invent business rules from column names alone.
