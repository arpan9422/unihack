package com.prism.productintelligence.evidence.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.evidence.dto.EvidenceResponse;
import com.prism.productintelligence.evidence.service.EvidenceService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class EvidenceController {

    private final EvidenceService evidenceService;

    public EvidenceController(EvidenceService evidenceService) {
        this.evidenceService = evidenceService;
    }

    @GetMapping("/api/attributes/{attributeId}/evidence")
    public ResponseEntity<ApiResponse<List<EvidenceResponse>>> getAttributeEvidence(@PathVariable UUID attributeId) {
        List<EvidenceResponse> response = evidenceService.getAttributeEvidence(attributeId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }
}
