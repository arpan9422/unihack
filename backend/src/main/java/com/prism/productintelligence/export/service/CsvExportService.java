package com.prism.productintelligence.export.service;

import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class CsvExportService {

    public byte[] exportProductCsv(UUID productId) {
        // TODO: Generate 252-column CSV export payload
        return new byte[0];
    }

    public byte[] exportProjectCsv(UUID projectId) {
        // TODO: Generate bulk project CSV export payload
        return new byte[0];
    }
}
