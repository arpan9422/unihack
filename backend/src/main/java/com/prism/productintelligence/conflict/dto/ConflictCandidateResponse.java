package com.prism.productintelligence.conflict.dto;

import java.util.UUID;

public class ConflictCandidateResponse {

    private UUID id;
    private UUID conflictId;
    private String candidateValue;
    private UUID sourceId;
    private String sourceUrl;
    private Double confidence;
    private String snippet;

    public UUID getId() {
        return id;
    }

    public void setId(UUID id) {
        this.id = id;
    }

    public UUID getConflictId() {
        return conflictId;
    }

    public void setConflictId(UUID conflictId) {
        this.conflictId = conflictId;
    }

    public String getCandidateValue() {
        return candidateValue;
    }

    public void setCandidateValue(String candidateValue) {
        this.candidateValue = candidateValue;
    }

    public UUID getSourceId() {
        return sourceId;
    }

    public void setSourceId(UUID sourceId) {
        this.sourceId = sourceId;
    }

    public String getSourceUrl() {
        return sourceUrl;
    }

    public void setSourceUrl(String sourceUrl) {
        this.sourceUrl = sourceUrl;
    }

    public Double getConfidence() {
        return confidence;
    }

    public void setConfidence(Double confidence) {
        this.confidence = confidence;
    }

    public String getSnippet() {
        return snippet;
    }

    public void setSnippet(String snippet) {
        this.snippet = snippet;
    }
}
