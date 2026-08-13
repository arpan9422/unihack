package com.prism.productintelligence.report.service;

import com.prism.productintelligence.report.dto.GenerateReportRequest;
import com.prism.productintelligence.report.dto.ReportResponse;
import com.prism.productintelligence.report.repository.ReportRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class ReportService {

    private final ReportRepository reportRepository;

    public ReportService(ReportRepository reportRepository) {
        this.reportRepository = reportRepository;
    }

    public ReportResponse generateReport(UUID productId, GenerateReportRequest request) {
        // TODO: Implement report generation
        return new ReportResponse();
    }

    public List<ReportResponse> getProductReports(UUID productId) {
        // TODO: Implement list product reports
        return List.of();
    }

    public ReportResponse getReport(UUID reportId) {
        // TODO: Implement get report by ID
        return new ReportResponse();
    }
}
