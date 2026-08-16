$ErrorActionPreference = "Stop"

Write-Host "=== PHASE 4 DATA PIPELINE TEST ===" -ForegroundColor Cyan

# 1. Create a dummy CSV file
$csvPath = "$PSScriptRoot\test_import.csv"
@"
Product Name,Brand,Manufacturer,Model Number,Category,Description,SKU,Voltage,Dimensions,Material
Widget Pro,Acme,Acme Corp,WP-100,Widgets,Premium widget,SKU-001,120V,10x10x10,Steel
Widget Lite,Acme,Acme Corp,WL-50,Widgets,Basic widget,SKU-002,110V,5x5x5,Plastic
"@ | Out-File -FilePath $csvPath -Encoding utf8
Write-Host "[1] Created mock CSV at $csvPath"

# 2. Get/Create User, Org, Project
$ts = [int][double]::Parse((Get-Date (Get-Date).ToUniversalTime() -UFormat %s))
$email = "p4_$ts@prism.io"
$u = Invoke-RestMethod -Uri "http://localhost:8080/api/users" -Method Post -ContentType "application/json" -Body "{`"email`":`"$email`",`"name`":`"P4 Tester`"}"
$userId = $u.id
$H = @{ "X-User-Id" = $userId }

$org = Invoke-RestMethod -Uri "http://localhost:8080/api/organizations" -Method Post -ContentType "application/json" -Headers $H -Body '{"name":"P4 Org","slug":"p4-org"}'
$orgId = $org.data.id

$proj = Invoke-RestMethod -Uri "http://localhost:8080/api/organizations/$orgId/projects" -Method Post -ContentType "application/json" -Headers $H -Body '{"name":"P4 Project"}'
$projectId = $proj.data.id
Write-Host "[2] Setup Project ID: $projectId"

# 3. CSV Import
Write-Host "[3] Uploading CSV to /import endpoint..."
# We have to build multipart form data manually in PowerShell v5
$boundary = [System.Guid]::NewGuid().ToString()
$LF = "`r`n"
$bodyLines = (
    "--$boundary",
    "Content-Disposition: form-data; name=`"file`"; filename=`"test_import.csv`"",
    "Content-Type: text/csv",
    "",
    (Get-Content $csvPath -Raw),
    "--$boundary--"
) -join $LF

$importResp = Invoke-RestMethod -Uri "http://localhost:8080/api/projects/$projectId/products/import" `
    -Method Post `
    -Headers @{ "X-User-Id" = $userId; "Content-Type" = "multipart/form-data; boundary=$boundary" } `
    -Body $bodyLines
Write-Host "    Import result:"
Write-Host "    Total rows: $($importResp.data.totalRows)"
Write-Host "    Products created: $($importResp.data.importedCount)"
Write-Host "    Attributes created: $($importResp.data.attributesCreated)"
if ($importResp.data.warnings.Count -gt 0) { Write-Host "    Warnings: $($importResp.data.warnings)" }

# Get first product ID
$productId = $importResp.data.productIds[0]

# 4. Standalone endpoints
Write-Host "[4] Testing Standalone Endpoints for Product $productId"
$attrs = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/attributes" -Method Get -Headers $H
Write-Host "    /attributes count: $($attrs.data.Count)"
foreach ($a in $attrs.data) {
    Write-Host "      - $($a.attributeName) = $($a.valueText) (Status: $($a.status))"
}

$sources = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/sources" -Method Get -Headers $H
Write-Host "    /sources count: $($sources.data.Count)"

$docs = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/documents" -Method Get -Headers $H
Write-Host "    /documents count: $($docs.data.Count)"

# 5. CSV Export
Write-Host "[5] Testing CSV Export for Product $productId"
$csvExport = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/export?format=csv" -Method Get -Headers $H
Write-Host "    /export result:"
Write-Host "---"
Write-Host $csvExport
Write-Host "---"

# Cleanup
Remove-Item $csvPath -Force
Write-Host "`n=== PHASE 4 E2E TESTS PASSED ===" -ForegroundColor Green
