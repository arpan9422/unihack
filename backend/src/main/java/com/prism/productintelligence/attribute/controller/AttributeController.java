package com.prism.productintelligence.attribute.controller;

import com.prism.productintelligence.attribute.dto.AttributeResponse;
import com.prism.productintelligence.attribute.dto.AttributeUpdateRequest;
import com.prism.productintelligence.attribute.service.AttributeService;
import com.prism.productintelligence.common.dto.ApiResponse;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class AttributeController {

    private final AttributeService attributeService;

    public AttributeController(AttributeService attributeService) {
        this.attributeService = attributeService;
    }

    @GetMapping("/api/products/{productId}/attributes")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<List<AttributeResponse>>> getProductAttributes(@PathVariable UUID productId) {
        List<AttributeResponse> response = attributeService.getProductAttributes(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PatchMapping("/api/attributes/{attributeId}")
    @PreAuthorize("@tenantSecurity.canAccessAttribute(#attributeId)")
    public ResponseEntity<ApiResponse<AttributeResponse>> updateAttribute(
            @PathVariable UUID attributeId,
            @RequestBody AttributeUpdateRequest request) {
        AttributeResponse response = attributeService.updateAttribute(attributeId, request);
        return ResponseEntity.ok(ApiResponse.success("Attribute updated successfully", response));
    }
}
