package com.prism.productintelligence.ingestion.service;

import com.prism.productintelligence.ingestion.dto.ImportResponse;
import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class ProductImportService {

    public ImportResponse importProducts(UUID projectId, String fileStorageKey) {
        // TODO: Implement batch product import
        return new ImportResponse();
    }
}
