package com.prism.productintelligence.report.service;

import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.enums.ReportFormat;
import com.prism.productintelligence.enums.ReportStatus;
import com.prism.productintelligence.enums.ReportType;
import com.prism.productintelligence.report.dto.GenerateReportRequest;
import com.prism.productintelligence.report.dto.ReportRequest;
import com.prism.productintelligence.report.dto.ReportResponse;
import com.prism.productintelligence.report.entity.Report;
import com.prism.productintelligence.report.repository.ReportRepository;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.UUID;

@Service
public class ReportService {

    private final ReportRepository reportRepository;
    private final ProductRepository productRepository;

    public ReportService(ReportRepository reportRepository, ProductRepository productRepository) {
        this.reportRepository = reportRepository;
        this.productRepository = productRepository;
    }

    @Transactional
    public ReportResponse requestReport(UUID productId, ReportRequest request) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found: " + productId));

        Report report = new Report();
        report.setProductId(product.getId());
        report.setProjectId(product.getProjectId());
        report.setReportType(request.getReportType() != null
                ? request.getReportType() : ReportType.COMPLIANCE);
        report.setReportFormat(request.getReportFormat() != null
                ? request.getReportFormat() : ReportFormat.PDF);
        report.setStatus(ReportStatus.PENDING);

        return toResponse(reportRepository.save(report));
    }

    /**
     * Compatibility wrapper for the original scaffold method name.
     */
    @Deprecated
    public ReportResponse generateReport(UUID productId, GenerateReportRequest request) {
        return requestReport(productId, request);
    }

    @Transactional(readOnly = true)
    public List<ReportResponse> getProductReports(UUID productId) {
        return reportRepository.findByProductId(productId).stream()
                .map(this::toResponse)
                .toList();
    }

    @Transactional(readOnly = true)
    public ReportResponse getReport(UUID reportId) {
        Report report = reportRepository.findById(reportId)
                .orElseThrow(() -> new ResourceNotFoundException("Report not found: " + reportId));
        return toResponse(report);
    }

    private ReportResponse toResponse(Report report) {
        ReportResponse response = new ReportResponse();
        response.setId(report.getId());
        response.setProductId(report.getProductId());
        response.setProjectId(report.getProjectId());
        response.setJobId(report.getJobId());
        response.setReportType(report.getReportType());
        response.setReportFormat(report.getReportFormat());
        response.setStatus(report.getStatus());
        response.setStoragePath(report.getStoragePath());
        response.setFileSize(report.getFileSize());
        response.setCreatedAt(report.getCreatedAt());
        response.setUpdatedAt(report.getUpdatedAt());
        return response;
    }
}
