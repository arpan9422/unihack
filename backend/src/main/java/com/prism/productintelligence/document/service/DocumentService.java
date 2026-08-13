package com.prism.productintelligence.document.service;

import com.prism.productintelligence.document.dto.DocumentResponse;
import com.prism.productintelligence.document.repository.DocumentRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class DocumentService {

    private final DocumentRepository documentRepository;

    public DocumentService(DocumentRepository documentRepository) {
        this.documentRepository = documentRepository;
    }

    public List<DocumentResponse> getProductDocuments(UUID productId) {
        // TODO: Implement list product documents
        return List.of();
    }
}
