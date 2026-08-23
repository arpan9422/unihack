package com.prism.productintelligence.source.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.source.dto.SourceResponse;
import com.prism.productintelligence.source.service.SourceService;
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
public class SourceController {

    private final SourceService sourceService;

    public SourceController(SourceService sourceService) {
        this.sourceService = sourceService;
    }

    @GetMapping("/api/products/{productId}/sources")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<List<SourceResponse>>> getProductSources(@PathVariable UUID productId) {
        List<SourceResponse> response = sourceService.getProductSources(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }
}
