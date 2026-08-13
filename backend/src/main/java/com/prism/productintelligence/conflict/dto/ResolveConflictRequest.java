package com.prism.productintelligence.conflict.dto;

import com.prism.productintelligence.enums.ResolutionMethod;
import jakarta.validation.constraints.NotBlank;

public class ResolveConflictRequest {

    @NotBlank(message = "Resolved value is required")
    private String resolvedValue;

    private ResolutionMethod resolutionMethod = ResolutionMethod.MANUAL_OVERRIDE;
    private String resolutionReason;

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
}
