package com.prism.productintelligence.conflict.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.conflict.dto.ConflictResponse;
import com.prism.productintelligence.conflict.dto.ResolveConflictRequest;
import com.prism.productintelligence.conflict.service.ConflictResolutionService;
import com.prism.productintelligence.conflict.service.ConflictService;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class ConflictController {

    private final ConflictService conflictService;
    private final ConflictResolutionService conflictResolutionService;

    public ConflictController(ConflictService conflictService, ConflictResolutionService conflictResolutionService) {
        this.conflictService = conflictService;
        this.conflictResolutionService = conflictResolutionService;
    }

    @GetMapping("/api/products/{productId}/conflicts")
    public ResponseEntity<ApiResponse<List<ConflictResponse>>> getProductConflicts(@PathVariable UUID productId) {
        List<ConflictResponse> response = conflictService.getProductConflicts(productId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @GetMapping("/api/conflicts/{conflictId}")
    public ResponseEntity<ApiResponse<ConflictResponse>> getConflict(@PathVariable UUID conflictId) {
        ConflictResponse response = conflictService.getConflict(conflictId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PostMapping("/api/conflicts/{conflictId}/resolve")
    public ResponseEntity<ApiResponse<ConflictResponse>> resolveConflict(
            @PathVariable UUID conflictId,
            @Valid @RequestBody ResolveConflictRequest request) {
        ConflictResponse response = conflictResolutionService.resolveConflict(conflictId, request);
        return ResponseEntity.ok(ApiResponse.success("Conflict resolved successfully", response));
    }

    @PostMapping("/api/conflicts/{conflictId}/dismiss")
    public ResponseEntity<ApiResponse<ConflictResponse>> dismissConflict(@PathVariable UUID conflictId) {
        ConflictResponse response = conflictResolutionService.dismissConflict(conflictId);
        return ResponseEntity.ok(ApiResponse.success("Conflict dismissed", response));
    }
}
