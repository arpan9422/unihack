package com.prism.productintelligence.ingestion.service;

import com.prism.productintelligence.ingestion.dto.ImportSummaryResponse;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.util.UUID;

@Service
public class CsvIngestionService {

    public ImportSummaryResponse processCsvFile(UUID projectId, MultipartFile file) {
        // TODO: Implement CSV parsing and ingestion
        return new ImportSummaryResponse();
    }
}
