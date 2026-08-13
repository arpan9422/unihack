package com.prism.productintelligence.conflict.dto;

import com.prism.productintelligence.enums.ConflictStatus;
import com.prism.productintelligence.enums.ConflictType;
import com.prism.productintelligence.enums.ResolutionMethod;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public class ConflictResponse {

    private UUID id;
    private UUID productId;
    private UUID attributeId;
    private String attributeName;
    private ConflictType conflictType;
    private ConflictStatus status;
    private String resolvedValue;
    private ResolutionMethod resolutionMethod;
    private String resolutionReason;
    private List<ConflictCandidateResponse> candidates;
    private Instant createdAt;

    public UUID getId() {
        return id;
    }

    public void setId(UUID id) {
        this.id = id;
    }

    public UUID getProductId() {
        return productId;
    }

    public void setProductId(UUID productId) {
        this.productId = productId;
    }

    public UUID getAttributeId() {
        return attributeId;
    }

    public void setAttributeId(UUID attributeId) {
        this.attributeId = attributeId;
    }

    public String getAttributeName() {
        return attributeName;
    }

    public void setAttributeName(String attributeName) {
        this.attributeName = attributeName;
    }

    public ConflictType getConflictType() {
        return conflictType;
    }

    public void setConflictType(ConflictType conflictType) {
        this.conflictType = conflictType;
    }

    public ConflictStatus getStatus() {
        return status;
    }

    public void setStatus(ConflictStatus status) {
        this.status = status;
    }

    public String getResolvedValue() {
        return resolvedValue;
    }

    public void setResolvedValue(String resolvedValue) {
        this.resolvedValue = resolvedValue;
    }

    public ResolutionMethod getResolutionMethod() {
        return resolutionMethod;
    }

    public void setResolutionMethod(ResolutionMethod resolutionMethod) {
        this.resolutionMethod = resolutionMethod;
    }

    public String getResolutionReason() {
        return resolutionReason;
    }

    public void setResolutionReason(String resolutionReason) {
        this.resolutionReason = resolutionReason;
    }

    public List<ConflictCandidateResponse> getCandidates() {
        return candidates;
    }

    public void setCandidates(List<ConflictCandidateResponse> candidates) {
        this.candidates = candidates;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(Instant createdAt) {
        this.createdAt = createdAt;
    }
}
