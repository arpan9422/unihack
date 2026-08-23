package com.prism.productintelligence.conflict.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.conflict.dto.ConflictResponse;
import com.prism.productintelligence.conflict.dto.ResolveConflictRequest;
import com.prism.productintelligence.conflict.service.ConflictService;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class ConflictController {

    private final ConflictService conflictService;

    public ConflictController(ConflictService conflictService) {
        this.conflictService = conflictService;
    }

    @GetMapping("/api/products/{productId}/conflicts")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<List<ConflictResponse>>> getProductConflicts(@PathVariable UUID productId) {
        List<ConflictResponse> response = conflictService.getProductConflicts(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @GetMapping("/api/conflicts/{conflictId}")
    @PreAuthorize("@tenantSecurity.canAccessConflict(#conflictId)")
    public ResponseEntity<ApiResponse<ConflictResponse>> getConflict(@PathVariable UUID conflictId) {
        ConflictResponse response = conflictService.getConflict(conflictId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PostMapping("/api/conflicts/{conflictId}/resolve")
    @PreAuthorize("@tenantSecurity.canAccessConflict(#conflictId)")
    public ResponseEntity<ApiResponse<ConflictResponse>> resolveConflict(
            @PathVariable UUID conflictId,
            @Valid @RequestBody ResolveConflictRequest request) {
        ConflictResponse response = conflictService.resolveConflict(conflictId, request);
        return ResponseEntity.ok(ApiResponse.success("Conflict resolved successfully", response));
    }

    @PostMapping("/api/conflicts/{conflictId}/dismiss")
    @PreAuthorize("@tenantSecurity.canAccessConflict(#conflictId)")
    public ResponseEntity<ApiResponse<ConflictResponse>> dismissConflict(@PathVariable UUID conflictId) {
        ConflictResponse response = conflictService.dismissConflict(conflictId);
        return ResponseEntity.ok(ApiResponse.success("Conflict dismissed", response));
    }
}
