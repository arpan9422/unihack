$ErrorActionPreference = "Stop"

# Wait for server to be up

Write-Host "Server is up!"

# 1. Create a Project
Write-Host "`n1. Creating Project..."
$projectPayload = @{
    name = "Test Project Phase 3"
    description = "Project for testing Intelligence endpoints"
} | ConvertTo-Json
$projectResponse = Invoke-RestMethod -Uri "http://localhost:8080/api/projects" -Method Post -ContentType "application/json" -Body $projectPayload
$projectId = $projectResponse.data.id
Write-Host "Created Project ID: $projectId"

# 2. Create a Product
Write-Host "`n2. Creating Product..."
$productPayload = @{
    productName = "Test Product AI"
    brand = "Acme"
    manufacturer = "Acme Corp"
} | ConvertTo-Json
$productResponse = Invoke-RestMethod -Uri "http://localhost:8080/api/projects/$projectId/products" -Method Post -ContentType "application/json" -Body $productPayload
$productId = $productResponse.data.id
Write-Host "Created Product ID: $productId"

# 3. Create a Job
Write-Host "`n3. Creating Intelligence Job..."
$jobPayload = @{
    jobType = "DOCUMENT_EXTRACTION"
} | ConvertTo-Json
$jobResponse = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/jobs" -Method Post -ContentType "application/json" -Body $jobPayload
$jobId = $jobResponse.data.id
Write-Host "Created Job ID: $jobId"

# 4. Trigger AI Result Webhook
Write-Host "`n4. Triggering AI Result Webhook..."
$aiResultPayload = @"
{
  "overallConfidence": 0.95,
  "resultSummary": "Processed successfully",
  "sources": [
    {
      "sourceId": "source_1",
      "sourceType": "MANUFACTURER_WEBSITE",
      "url": "https://acme.com/test-product",
      "name": "Acme Official Specs",
      "trustScore": 100,
      "documents": [
        {
          "documentId": "doc_1",
          "documentType": "DATASHEET",
          "url": "https://acme.com/test-product.pdf"
        }
      ]
    }
  ],
  "attributes": [
    {
      "attributeName": "Power Consumption",
      "normalizedName": "power_consumption",
      "valueNumber": 50.0,
      "valueUnit": "W",
      "status": "EXTRACTED",
      "confidence": 0.99,
      "evidence": [
        {
          "sourceId": "source_1",
          "documentId": "doc_1",
          "pageNumber": 2,
          "snippet": "Power usage: 50W max",
          "extractionMethod": "AI_VISION",
          "confidence": 0.99
        }
      ]
    }
  ],
  "conflicts": [
    {
      "attributeName": "Weight",
      "normalizedName": "weight",
      "conflictType": "VALUE_MISMATCH",
      "description": "Found multiple weights for the product.",
      "candidates": [
        {
          "valueNumber": 2.5,
          "valueUnit": "kg"
        },
        {
          "valueNumber": 2.8,
          "valueUnit": "kg"
        }
      ]
    }
  ]
}
"@

Invoke-RestMethod -Uri "http://localhost:8080/internal/jobs/$jobId/result" -Method Post -ContentType "application/json" -Headers @{"X-Internal-Token"="dev-secret"} -Body $aiResultPayload
Write-Host "AI Result sent successfully!"

# 5. Fetch Intelligence Endpoint
Write-Host "`n5. Fetching Product Intelligence..."
$intelligenceResponse = Invoke-RestMethod -Uri "http://localhost:8080/api/products/$productId/intelligence" -Method Get
Write-Host "Product Intelligence Response:"
$intelligenceResponse.data | ConvertTo-Json -Depth 5
