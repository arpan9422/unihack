$ErrorActionPreference = "Stop"

Write-Host "=== PHASE 5 REPORTS TEST ===" -ForegroundColor Cyan

# 1. Get/Create User, Org, Project
$ts = [int][double]::Parse((Get-Date (Get-Date).ToUniversalTime() -UFormat %s))
$email = "p5_$ts@prism.io"
$u = Invoke-RestMethod -Uri "http://localhost:8080/api/users" -Method Post -ContentType "application/json" -Body "{`"email`":`"$email`",`"name`":`"P5 Tester`"}"
$userId = $u.id
$H = @{ "X-User-Id" = $userId }

$org = Invoke-RestMethod -Uri "http://localhost:8080/api/organizations" -Method Post -ContentType "application/json" -Headers $H -Body '{"name":"P5 Org","slug":"p5-org"}'
$orgId = $org.data.id

$proj = Invoke-RestMethod -Uri "http://localhost:8080/api/organizations/$orgId/projects" -Method Post -ContentType "application/json" -Headers $H -Body '{"name":"P5 Project"}'
$projectId = $proj.data.id
Write-Host "[1] Setup Project ID: $projectId"

# Create a Product
$prod = Invoke-RestMethod -Uri "http://localhost:8080/api/projects/$projectId/products" -Method Post -ContentType "application/json" -Headers $H -Body '{"productName":"Test Product P5"}'
$productId = $prod.data.id
Write-Host "[2] Created Product ID: $productId"

# 2. Request a Report
Write-Host "[3] Requesting a new Report..."
$reportReqBody = '{"reportType":"COMPLIANCE","reportFormat":"PDF"}'
$reportResp = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/reports" -Method Post -ContentType "application/json" -Headers $H -Body $reportReqBody
$reportId = $reportResp.data.id

Write-Host "    Report ID: $reportId"
Write-Host "    Report Status: $($reportResp.data.status)"
Write-Host "    Report Type: $($reportResp.data.reportType)"

if ($reportResp.data.status -ne "PENDING") {
    Write-Error "Expected report status to be PENDING, got $($reportResp.data.status)"
}

# 3. List Reports
Write-Host "[4] Listing Reports for Product..."
$reportsList = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/reports" -Method Get -Headers $H
$found = $false
foreach ($r in $reportsList.data) {
    if ($r.id -eq $reportId) {
        $found = $true
    }
}
if (-not $found) {
    Write-Error "Report ID $reportId not found in product reports list"
}
Write-Host "    Found $( $reportsList.data.Count ) reports. Successfully retrieved list."

# 4. Get Report
Write-Host "[5] Getting specific Report..."
$singleReport = Invoke-RestMethod -Uri "http://localhost:8080/api/reports/$reportId" -Method Get -Headers $H
Write-Host "    Retrieved Report ID: $($singleReport.data.id) with status: $($singleReport.data.status)"

if ($singleReport.data.id -ne $reportId) {
    Write-Error "Returned report ID does not match requested report ID"
}

Write-Host "`n=== PHASE 5 E2E TESTS PASSED ===" -ForegroundColor Green
