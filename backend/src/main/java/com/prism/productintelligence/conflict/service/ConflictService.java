package com.prism.productintelligence.conflict.service;

import com.prism.productintelligence.attribute.entity.ProductAttribute;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.conflict.dto.ConflictCandidateResponse;
import com.prism.productintelligence.conflict.dto.ConflictResponse;
import com.prism.productintelligence.conflict.dto.ResolveConflictRequest;
import com.prism.productintelligence.conflict.entity.Conflict;
import com.prism.productintelligence.conflict.entity.ConflictCandidate;
import com.prism.productintelligence.conflict.repository.ConflictCandidateRepository;
import com.prism.productintelligence.conflict.repository.ConflictRepository;
import com.prism.productintelligence.enums.AttributeStatus;
import com.prism.productintelligence.enums.ConflictStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import java.util.stream.Collectors;

@Service
public class ConflictService {

    private final ConflictRepository conflictRepository;
    private final ConflictCandidateRepository candidateRepository;
    private final ProductAttributeRepository attributeRepository;

    public ConflictService(ConflictRepository conflictRepository,
                           ConflictCandidateRepository candidateRepository,
                           ProductAttributeRepository attributeRepository) {
        this.conflictRepository = conflictRepository;
        this.candidateRepository = candidateRepository;
        this.attributeRepository = attributeRepository;
    }

    @Transactional(readOnly = true)
    public List<ConflictResponse> getProductConflicts(UUID productId) {
        return conflictRepository.findByProductId(productId).stream()
                .map(this::toResponse)
                .collect(Collectors.toList());
    }

    @Transactional(readOnly = true)
    public ConflictResponse getConflict(UUID conflictId) {
        Conflict conflict = conflictRepository.findById(conflictId)
                .orElseThrow(() -> new ResourceNotFoundException("Conflict not found: " + conflictId));
        return toResponse(conflict);
    }

    @Transactional
    public ConflictResponse resolveConflict(UUID conflictId, ResolveConflictRequest request) {
        Conflict conflict = conflictRepository.findById(conflictId)
                .orElseThrow(() -> new ResourceNotFoundException("Conflict not found: " + conflictId));

        if (conflict.getStatus() == ConflictStatus.RESOLVED || conflict.getStatus() == ConflictStatus.DISMISSED) {
            throw new IllegalStateException("Conflict is already " + conflict.getStatus());
        }

        conflict.setStatus(ConflictStatus.RESOLVED);
        conflict.setResolvedValue(request.getResolvedValue());
        conflict.setResolutionMethod(request.getResolutionMethod());
        conflict.setResolutionReason(request.getResolutionReason());
        conflict.setResolvedAt(Instant.now());

        conflict = conflictRepository.save(conflict);
        final Conflict savedConflict = conflict;

        // Upsert the resolved value back into the product_attributes table
        ProductAttribute attribute = attributeRepository.findByProductId(savedConflict.getProductId()).stream()
                .filter(a -> savedConflict.getNormalizedName() != null
                        && savedConflict.getNormalizedName().equals(a.getNormalizedName()))
                .findFirst()
                .orElseGet(() -> {
                    ProductAttribute newAttr = new ProductAttribute();
                    newAttr.setProductId(savedConflict.getProductId());
                    newAttr.setJobId(savedConflict.getJobId());
                    newAttr.setAttributeName(savedConflict.getAttributeName());
                    newAttr.setNormalizedName(savedConflict.getNormalizedName() != null
                            ? savedConflict.getNormalizedName() : savedConflict.getAttributeName());
                    return newAttr;
                });

        attribute.setValueText(request.getResolvedValue());
        attribute.setStatus(AttributeStatus.VERIFIED);
        attribute.setConfidence(1.0); // Human-verified → full confidence
        attributeRepository.save(attribute);

        return toResponse(savedConflict);
    }

    @Transactional
    public ConflictResponse dismissConflict(UUID conflictId) {
        Conflict conflict = conflictRepository.findById(conflictId)
                .orElseThrow(() -> new ResourceNotFoundException("Conflict not found: " + conflictId));

        conflict.setStatus(ConflictStatus.DISMISSED);
        conflict.setResolvedAt(Instant.now());

        return toResponse(conflictRepository.save(conflict));
    }

    // -------------------------------------------------------------------------
    // Mapping helpers
    // -------------------------------------------------------------------------

    private ConflictResponse toResponse(Conflict conflict) {
        ConflictResponse r = new ConflictResponse();
        r.setId(conflict.getId());
        r.setProductId(conflict.getProductId());
        r.setAttributeId(conflict.getAttributeId());
        r.setAttributeName(conflict.getAttributeName());
        r.setConflictType(conflict.getConflictType());
        r.setStatus(conflict.getStatus());
        r.setResolvedValue(conflict.getResolvedValue());
        r.setResolutionMethod(conflict.getResolutionMethod());
        r.setResolutionReason(conflict.getResolutionReason());

        List<ConflictCandidate> candidates = candidateRepository.findByConflictId(conflict.getId());
        r.setCandidates(candidates.stream().map(this::toCandidateResponse).collect(Collectors.toList()));

        return r;
    }

    private ConflictCandidateResponse toCandidateResponse(ConflictCandidate c) {
        ConflictCandidateResponse r = new ConflictCandidateResponse();
        r.setId(c.getId());
        r.setConflictId(c.getConflictId());
        r.setValueText(c.getValueText());
        r.setValueNumber(c.getValueNumber());
        r.setConfidence(c.getConfidence());
        r.setSnippet(c.getSnippet());
        r.setIsSelected(c.getIsSelected());
        return r;
    }
}
