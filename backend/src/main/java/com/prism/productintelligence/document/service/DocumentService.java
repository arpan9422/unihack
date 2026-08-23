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
        return documentRepository.findByProductId(productId).stream()
                .map(this::toResponse)
                .toList();
    }

    private DocumentResponse toResponse(com.prism.productintelligence.document.entity.Document doc) {
        DocumentResponse r = new DocumentResponse();
        r.setId(doc.getId());
        r.setProductId(doc.getProductId());
        r.setSourceId(doc.getSourceId());
        r.setFileName(doc.getFileName());
        r.setDocumentType(doc.getDocumentType());
        r.setStoragePath(doc.getStoragePath());
        r.setStatus(doc.getStatus());
        r.setFileSize(doc.getFileSize());
        r.setMimeType(doc.getMimeType());
        r.setCreatedAt(doc.getCreatedAt());
        return r;
    }
}
