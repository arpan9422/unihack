package com.prism.productintelligence.evidence.service;

import com.prism.productintelligence.evidence.dto.EvidenceResponse;
import com.prism.productintelligence.evidence.repository.AttributeEvidenceRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class EvidenceService {

    private final AttributeEvidenceRepository evidenceRepository;

    public EvidenceService(AttributeEvidenceRepository evidenceRepository) {
        this.evidenceRepository = evidenceRepository;
    }

    public List<EvidenceResponse> getAttributeEvidence(UUID attributeId) {
        // TODO: Implement list attribute evidence
        return List.of();
    }
}
