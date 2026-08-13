package com.prism.productintelligence.report.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.report.dto.GenerateReportRequest;
import com.prism.productintelligence.report.dto.ReportResponse;
import com.prism.productintelligence.report.service.ReportService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class ReportController {

    private final ReportService reportService;

    public ReportController(ReportService reportService) {
        this.reportService = reportService;
    }

    @PostMapping("/api/products/{productId}/reports")
    public ResponseEntity<ApiResponse<ReportResponse>> generateReport(
            @PathVariable UUID productId,
            @Valid @RequestBody GenerateReportRequest request) {
        ReportResponse response = reportService.generateReport(productId, request);
        return new ResponseEntity<>(ApiResponse.success("Report generation requested", response), HttpStatus.CREATED);
    }

    @GetMapping("/api/products/{productId}/reports")
    public ResponseEntity<ApiResponse<List<ReportResponse>>> getProductReports(@PathVariable UUID productId) {
        List<ReportResponse> response = reportService.getProductReports(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @GetMapping("/api/reports/{reportId}")
    public ResponseEntity<ApiResponse<ReportResponse>> getReport(@PathVariable UUID reportId) {
        ReportResponse response = reportService.getReport(reportId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }
}
