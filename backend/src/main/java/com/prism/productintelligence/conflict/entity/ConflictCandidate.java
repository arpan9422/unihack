package com.prism.productintelligence.conflict.entity;

import com.prism.productintelligence.common.entity.BaseCreatedEntity;
import com.prism.productintelligence.enums.ExtractionMethod;
import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;
import java.util.UUID;

@Entity
@Table(name = "conflict_candidates")
public class ConflictCandidate extends BaseCreatedEntity {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(name = "conflict_id", nullable = false)
    private UUID conflictId;

    @Column(name = "source_id")
    private UUID sourceId;

    @Column(name = "evidence_id")
    private UUID evidenceId;

    @Column(name = "value_text")
    private String valueText;

    @Column(name = "value_number")
    private Double valueNumber;

    @Column(name = "value_unit")
    private String valueUnit;

    @Column(name = "value_json")
    private String valueJson;

    private Double confidence;

    @Column(name = "source_url")
    private String sourceUrl;

    @Column(columnDefinition = "TEXT")
    private String snippet;

    @Enumerated(EnumType.STRING)
    @JdbcTypeCode(SqlTypes.NAMED_ENUM)
    @Column(name = "extraction_method")
    private ExtractionMethod extractionMethod;

    @Column(name = "is_selected")
    private Boolean isSelected = false;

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

    public UUID getSourceId() {
        return sourceId;
    }

    public void setSourceId(UUID sourceId) {
        this.sourceId = sourceId;
    }

    public UUID getEvidenceId() {
        return evidenceId;
    }

    public void setEvidenceId(UUID evidenceId) {
        this.evidenceId = evidenceId;
    }

    public String getValueText() {
        return valueText;
    }

    public void setValueText(String valueText) {
        this.valueText = valueText;
    }

    public Double getValueNumber() {
        return valueNumber;
    }

    public void setValueNumber(Double valueNumber) {
        this.valueNumber = valueNumber;
    }

    public String getValueUnit() {
        return valueUnit;
    }

    public void setValueUnit(String valueUnit) {
        this.valueUnit = valueUnit;
    }

    public String getValueJson() {
        return valueJson;
    }

    public void setValueJson(String valueJson) {
        this.valueJson = valueJson;
    }

    public Double getConfidence() {
        return confidence;
    }

    public void setConfidence(Double confidence) {
        this.confidence = confidence;
    }

    public String getSourceUrl() {
        return sourceUrl;
    }

    public void setSourceUrl(String sourceUrl) {
        this.sourceUrl = sourceUrl;
    }

    public String getSnippet() {
        return snippet;
    }

    public void setSnippet(String snippet) {
        this.snippet = snippet;
    }

    public ExtractionMethod getExtractionMethod() {
        return extractionMethod;
    }

    public void setExtractionMethod(ExtractionMethod extractionMethod) {
        this.extractionMethod = extractionMethod;
    }

    public Boolean getIsSelected() {
        return isSelected;
    }

    public void setIsSelected(Boolean isSelected) {
        this.isSelected = isSelected;
    }
}
