package com.prism.productintelligence.document.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.document.dto.DocumentResponse;
import com.prism.productintelligence.document.service.DocumentService;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class DocumentController {

    private final DocumentService documentService;

    public DocumentController(DocumentService documentService) {
        this.documentService = documentService;
    }

    @GetMapping("/api/products/{productId}/documents")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<List<DocumentResponse>>> getProductDocuments(@PathVariable UUID productId) {
        List<DocumentResponse> response = documentService.getProductDocuments(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }
}
