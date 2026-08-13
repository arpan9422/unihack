package com.prism.productintelligence.export.controller;

import com.prism.productintelligence.export.service.CsvExportService;
import com.prism.productintelligence.export.service.JsonExportService;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

@RestController
@RequestMapping
public class ExportController {

    private final CsvExportService csvExportService;
    private final JsonExportService jsonExportService;

    public ExportController(CsvExportService csvExportService, JsonExportService jsonExportService) {
        this.csvExportService = csvExportService;
        this.jsonExportService = jsonExportService;
    }

    @GetMapping(value = "/api/products/{productId}/export/csv", produces = "text/csv")
    public ResponseEntity<byte[]> exportProductCsv(@PathVariable UUID productId) {
        byte[] csvData = csvExportService.exportProductCsv(productId);
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"product-" + productId + ".csv\"")
                .contentType(MediaType.parseMediaType("text/csv"))
                .body(csvData);
    }

    @GetMapping(value = "/api/products/{productId}/export/json", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<String> exportProductJson(@PathVariable UUID productId) {
        String json = jsonExportService.exportProductJson(productId);
        return ResponseEntity.ok(json);
    }
}
