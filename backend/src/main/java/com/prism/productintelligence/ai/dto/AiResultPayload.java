package com.prism.productintelligence.ai.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.prism.productintelligence.enums.*;

import java.util.List;

/**
 * DTO that represents the JSON payload sent back by the AI backend
 * when a job completes. All enum fields use String to be tolerant of
 * unknown values from the AI; the parsing service maps them to
 * validated enums with safe fallbacks.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public class AiResultPayload {

    private List<SourceDto> sources;
    private List<AttributeDto> attributes;
    private List<ConflictDto> conflicts;
    private Double overallConfidence;
    private String resultSummary;

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class SourceDto {
        private String sourceId;
        private String sourceType;   // mapped to SourceType enum in service
        private String url;
        private String name;
        private Integer trustScore;
        private List<DocumentDto> documents;

        public String getSourceId() { return sourceId; }
        public void setSourceId(String sourceId) { this.sourceId = sourceId; }
        public String getSourceType() { return sourceType; }
        public void setSourceType(String sourceType) { this.sourceType = sourceType; }
        public String getUrl() { return url; }
        public void setUrl(String url) { this.url = url; }
        public String getName() { return name; }
        public void setName(String name) { this.name = name; }
        public Integer getTrustScore() { return trustScore; }
        public void setTrustScore(Integer trustScore) { this.trustScore = trustScore; }
        public List<DocumentDto> getDocuments() { return documents; }
        public void setDocuments(List<DocumentDto> documents) { this.documents = documents; }
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class DocumentDto {
        private String documentId;
        private String documentType; // mapped to DocumentType enum in service
        private String url;

        public String getDocumentId() { return documentId; }
        public void setDocumentId(String documentId) { this.documentId = documentId; }
        public String getDocumentType() { return documentType; }
        public void setDocumentType(String documentType) { this.documentType = documentType; }
        public String getUrl() { return url; }
        public void setUrl(String url) { this.url = url; }
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class AttributeDto {
        private String attributeName;
        private String normalizedName;
        private String valueText;
        private Double valueNumber;
        private String valueUnit;
        private String valueJson;
        private String status;           // mapped to AttributeStatus enum in service
        private Double confidence;
        private String validationStatus; // mapped to ValidationStatus enum in service
        private List<EvidenceDto> evidence;

        public String getAttributeName() { return attributeName; }
        public void setAttributeName(String attributeName) { this.attributeName = attributeName; }
        public String getNormalizedName() { return normalizedName; }
        public void setNormalizedName(String normalizedName) { this.normalizedName = normalizedName; }
        public String getValueText() { return valueText; }
        public void setValueText(String valueText) { this.valueText = valueText; }
        public Double getValueNumber() { return valueNumber; }
        public void setValueNumber(Double valueNumber) { this.valueNumber = valueNumber; }
        public String getValueUnit() { return valueUnit; }
        public void setValueUnit(String valueUnit) { this.valueUnit = valueUnit; }
        public String getValueJson() { return valueJson; }
        public void setValueJson(String valueJson) { this.valueJson = valueJson; }
        public String getStatus() { return status; }
        public void setStatus(String status) { this.status = status; }
        public Double getConfidence() { return confidence; }
        public void setConfidence(Double confidence) { this.confidence = confidence; }
        public String getValidationStatus() { return validationStatus; }
        public void setValidationStatus(String validationStatus) { this.validationStatus = validationStatus; }
        public List<EvidenceDto> getEvidence() { return evidence; }
        public void setEvidence(List<EvidenceDto> evidence) { this.evidence = evidence; }
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class EvidenceDto {
        private String sourceId;
        private String documentId;
        private Integer pageNumber;
        private String snippet;
        private String extractionMethod; // mapped to ExtractionMethod enum in service
        private Double confidence;

        public String getSourceId() { return sourceId; }
        public void setSourceId(String sourceId) { this.sourceId = sourceId; }
        public String getDocumentId() { return documentId; }
        public void setDocumentId(String documentId) { this.documentId = documentId; }
        public Integer getPageNumber() { return pageNumber; }
        public void setPageNumber(Integer pageNumber) { this.pageNumber = pageNumber; }
        public String getSnippet() { return snippet; }
        public void setSnippet(String snippet) { this.snippet = snippet; }
        public String getExtractionMethod() { return extractionMethod; }
        public void setExtractionMethod(String extractionMethod) { this.extractionMethod = extractionMethod; }
        public Double getConfidence() { return confidence; }
        public void setConfidence(Double confidence) { this.confidence = confidence; }
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class ConflictDto {
        private String attributeName;
        private String normalizedName;
        private String conflictType;  // mapped to ConflictType enum in service
        private String description;
        private List<CandidateDto> candidates;

        public String getAttributeName() { return attributeName; }
        public void setAttributeName(String attributeName) { this.attributeName = attributeName; }
        public String getNormalizedName() { return normalizedName; }
        public void setNormalizedName(String normalizedName) { this.normalizedName = normalizedName; }
        public String getConflictType() { return conflictType; }
        public void setConflictType(String conflictType) { this.conflictType = conflictType; }
        public String getDescription() { return description; }
        public void setDescription(String description) { this.description = description; }
        public List<CandidateDto> getCandidates() { return candidates; }
        public void setCandidates(List<CandidateDto> candidates) { this.candidates = candidates; }
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class CandidateDto {
        private String valueText;
        private Double valueNumber;
        private String valueUnit;
        private String valueJson;
        private List<EvidenceDto> evidence;

        public String getValueText() { return valueText; }
        public void setValueText(String valueText) { this.valueText = valueText; }
        public Double getValueNumber() { return valueNumber; }
        public void setValueNumber(Double valueNumber) { this.valueNumber = valueNumber; }
        public String getValueUnit() { return valueUnit; }
        public void setValueUnit(String valueUnit) { this.valueUnit = valueUnit; }
        public String getValueJson() { return valueJson; }
        public void setValueJson(String valueJson) { this.valueJson = valueJson; }
        public List<EvidenceDto> getEvidence() { return evidence; }
        public void setEvidence(List<EvidenceDto> evidence) { this.evidence = evidence; }
    }

    // Root getters/setters
    public List<SourceDto> getSources() { return sources; }
    public void setSources(List<SourceDto> sources) { this.sources = sources; }
    public List<AttributeDto> getAttributes() { return attributes; }
    public void setAttributes(List<AttributeDto> attributes) { this.attributes = attributes; }
    public List<ConflictDto> getConflicts() { return conflicts; }
    public void setConflicts(List<ConflictDto> conflicts) { this.conflicts = conflicts; }
    public Double getOverallConfidence() { return overallConfidence; }
    public void setOverallConfidence(Double overallConfidence) { this.overallConfidence = overallConfidence; }
    public String getResultSummary() { return resultSummary; }
    public void setResultSummary(String resultSummary) { this.resultSummary = resultSummary; }
}
