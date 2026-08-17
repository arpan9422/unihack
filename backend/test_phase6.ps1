$ErrorActionPreference = "Stop"

Write-Host "=== PHASE 6 SECURITY / TENANT ISOLATION TEST ===" -ForegroundColor Cyan

$BASE = "http://localhost:8080"
$ts   = [int][double]::Parse((Get-Date (Get-Date).ToUniversalTime() -UFormat %s))

function Invoke-Safe {
    param([string]$Uri, [string]$Method = "GET", [hashtable]$Headers = @{}, [string]$Body = $null, [string]$ContentType = "application/json")
    try {
        $params = @{ Uri = $Uri; Method = $Method; Headers = $Headers }
        if ($Body) { $params.Body = $Body; $params.ContentType = $ContentType }
        $resp = Invoke-WebRequest @params -UseBasicParsing
        return [int]$resp.StatusCode
    } catch {
        $ex = $_.Exception
        if ($ex -is [System.Net.WebException] -and $ex.Response -ne $null) {
            return [int]$ex.Response.StatusCode
        }
        throw
    }
}

# ---------------------------------------------------------------------------
# SETUP: User A  -- Org A  -- Product A
# ---------------------------------------------------------------------------
Write-Host "[1] Creating User A + Org A + Product A..." -ForegroundColor Yellow

$userA = Invoke-RestMethod -Uri "$BASE/api/users" -Method Post -ContentType "application/json" `
    -Body "{`"email`":`"p6a_$ts@prism.io`",`"name`":`"P6 User A`"}"
$uidA  = $userA.id
$HA    = @{ "X-User-Id" = $uidA }

$orgA = Invoke-RestMethod -Uri "$BASE/api/organizations" -Method Post -ContentType "application/json" -Headers $HA `
    -Body '{"name":"Org A P6","slug":"org-a-p6-ts"}'
$orgIdA = $orgA.data.id

$projA = Invoke-RestMethod -Uri "$BASE/api/organizations/$orgIdA/projects" -Method Post -ContentType "application/json" -Headers $HA `
    -Body '{"name":"Project A P6"}'
$projIdA = $projA.data.id

$prodA = Invoke-RestMethod -Uri "$BASE/api/projects/$projIdA/products" -Method Post -ContentType "application/json" -Headers $HA `
    -Body '{"productName":"Product A P6"}'
$prodIdA = $prodA.data.id

Write-Host "   User A: $uidA | Org A: $orgIdA | Project A: $projIdA | Product A: $prodIdA"

# ---------------------------------------------------------------------------
# SETUP: User B  -- Org B  -- Product B
# ---------------------------------------------------------------------------
Write-Host "[2] Creating User B + Org B + Product B..." -ForegroundColor Yellow

$userB = Invoke-RestMethod -Uri "$BASE/api/users" -Method Post -ContentType "application/json" `
    -Body "{`"email`":`"p6b_$ts@prism.io`",`"name`":`"P6 User B`"}"
$uidB  = $userB.id
$HB    = @{ "X-User-Id" = $uidB }

$orgB = Invoke-RestMethod -Uri "$BASE/api/organizations" -Method Post -ContentType "application/json" -Headers $HB `
    -Body '{"name":"Org B P6","slug":"org-b-p6-ts"}'
$orgIdB = $orgB.data.id

$projB = Invoke-RestMethod -Uri "$BASE/api/organizations/$orgIdB/projects" -Method Post -ContentType "application/json" -Headers $HB `
    -Body '{"name":"Project B P6"}'
$projIdB = $projB.data.id

$prodB = Invoke-RestMethod -Uri "$BASE/api/projects/$projIdB/products" -Method Post -ContentType "application/json" -Headers $HB `
    -Body '{"productName":"Product B P6"}'
$prodIdB = $prodB.data.id

Write-Host "   User B: $uidB | Org B: $orgIdB | Project B: $projIdB | Product B: $prodIdB"

# ---------------------------------------------------------------------------
# TEST 1: User A can read their OWN product (200)
# ---------------------------------------------------------------------------
Write-Host "[3] User A reads Product A (expect 200)..." -ForegroundColor Yellow
$code = Invoke-Safe -Uri "$BASE/api/products/$prodIdA" -Method "GET" -Headers $HA
if ($code -ne 200) { Write-Error "FAIL: Expected 200, got $code" }
Write-Host "    PASS ($code)" -ForegroundColor Green

# ---------------------------------------------------------------------------
# TEST 2: User A CANNOT read Product B (403)
# ---------------------------------------------------------------------------
Write-Host "[4] User A reads Product B (expect 403)..." -ForegroundColor Yellow
$code = Invoke-Safe -Uri "$BASE/api/products/$prodIdB" -Method "GET" -Headers $HA
if ($code -ne 403) { Write-Error "FAIL: Expected 403, got $code. TENANT ISOLATION BREACH!" }
Write-Host "    PASS ($code)" -ForegroundColor Green

# ---------------------------------------------------------------------------
# TEST 3: User B can read their OWN project (200)
# ---------------------------------------------------------------------------
Write-Host "[5] User B reads Project B (expect 200)..." -ForegroundColor Yellow
$code = Invoke-Safe -Uri "$BASE/api/projects/$projIdB" -Method "GET" -Headers $HB
if ($code -ne 200) { Write-Error "FAIL: Expected 200, got $code" }
Write-Host "    PASS ($code)" -ForegroundColor Green

# ---------------------------------------------------------------------------
# TEST 4: User B CANNOT read Project A (403)
# ---------------------------------------------------------------------------
Write-Host "[6] User B reads Project A (expect 403)..." -ForegroundColor Yellow
$code = Invoke-Safe -Uri "$BASE/api/projects/$projIdA" -Method "GET" -Headers $HB
if ($code -ne 403) { Write-Error "FAIL: Expected 403, got $code. TENANT ISOLATION BREACH!" }
Write-Host "    PASS ($code)" -ForegroundColor Green

# ---------------------------------------------------------------------------
# TEST 5: User A CANNOT list products of Project B (403)
# ---------------------------------------------------------------------------
Write-Host "[7] User A lists products in Project B (expect 403)..." -ForegroundColor Yellow
$code = Invoke-Safe -Uri "$BASE/api/projects/$projIdB/products" -Method "GET" -Headers $HA
if ($code -ne 403) { Write-Error "FAIL: Expected 403, got $code. TENANT ISOLATION BREACH!" }
Write-Host "    PASS ($code)" -ForegroundColor Green

# ---------------------------------------------------------------------------
# TEST 6: Unauthenticated request is 403
# ---------------------------------------------------------------------------
Write-Host "[8] Unauthenticated request to Product A (expect 403)..." -ForegroundColor Yellow
$code = Invoke-Safe -Uri "$BASE/api/products/$prodIdA" -Method "GET" -Headers @{}
if ($code -ne 403) { Write-Error "FAIL: Expected 403, got $code" }
Write-Host "    PASS ($code)" -ForegroundColor Green

Write-Host "`n=== PHASE 6 ALL TENANT ISOLATION TESTS PASSED ===" -ForegroundColor Green
