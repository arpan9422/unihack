package com.prism.productintelligence.ingestion.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.ingestion.dto.ImportSummaryResponse;
import com.prism.productintelligence.ingestion.service.CsvIngestionService;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.UUID;

@RestController
@RequestMapping
public class IngestionController {

    private final CsvIngestionService csvIngestionService;

    public IngestionController(CsvIngestionService csvIngestionService) {
        this.csvIngestionService = csvIngestionService;
    }

    @PostMapping("/api/projects/{projectId}/products/import")
    @PreAuthorize("@tenantSecurity.canAccessProject(#projectId)")
    public ResponseEntity<ApiResponse<ImportSummaryResponse>> importProductsCsv(
            @PathVariable UUID projectId,
            @RequestParam("file") MultipartFile file) {
        ImportSummaryResponse response = csvIngestionService.processCsvFile(projectId, file);
        return ResponseEntity.ok(ApiResponse.success("CSV import initiated successfully", response));
    }
}
