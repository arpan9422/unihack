package com.prism.productintelligence.report.dto;

import com.prism.productintelligence.enums.ReportFormat;
import com.prism.productintelligence.enums.ReportType;

public class GenerateReportRequest {

    private ReportType reportType = ReportType.COMPLIANCE;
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
