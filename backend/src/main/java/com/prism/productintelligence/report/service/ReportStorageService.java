package com.prism.productintelligence.report.service;

import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class ReportStorageService {

    public String saveReportFile(UUID reportId, byte[] reportData, String fileName) {
        // TODO: Store generated report document in object storage
        return "reports/" + reportId + "/" + fileName;
    }
}
