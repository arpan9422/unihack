package com.prism.productintelligence.report.dto;

import com.prism.productintelligence.enums.ReportFormat;
import com.prism.productintelligence.enums.ReportType;
import jakarta.validation.constraints.NotNull;

/**
 * Request parameters for an asynchronously generated report.
 */
public class ReportRequest {

    @NotNull(message = "Report type is required")
    private ReportType reportType = ReportType.COMPLIANCE;

    @NotNull(message = "Report format is required")
    private ReportFormat reportFormat = ReportFormat.PDF;

    public ReportType getReportType() {
        return reportType;
    }

    public void setReportType(ReportType reportType) {
        this.reportType = reportType;
    }

    public ReportFormat getReportFormat() {
        return reportFormat;
    }

    public void setReportFormat(ReportFormat reportFormat) {
        this.reportFormat = reportFormat;
    }
}
