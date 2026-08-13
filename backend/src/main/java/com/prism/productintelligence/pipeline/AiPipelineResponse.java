package com.prism.productintelligence.pipeline;

import com.prism.productintelligence.enums.JobStatus;

import java.util.List;
import java.util.Map;

public class AiPipelineResponse {

    private JobStatus status;
    private Map<String, Object> identity;
    private List<Map<String, Object>> attributes;
    private List<String> missingFields;
    private List<Map<String, Object>> conflicts;
    private Map<String, Object> resultSummary;

    public JobStatus getStatus() {
        return status;
    }

    public void setStatus(JobStatus status) {
        this.status = status;
    }

    public Map<String, Object> getIdentity() {
        return identity;
    }

    public void setIdentity(Map<String, Object> identity) {
        this.identity = identity;
    }

    public List<Map<String, Object>> getAttributes() {
        return attributes;
    }

    public void setAttributes(List<Map<String, Object>> attributes) {
        this.attributes = attributes;
    }

    public List<String> getMissingFields() {
        return missingFields;
    }

    public void setMissingFields(List<String> missingFields) {
        this.missingFields = missingFields;
    }

    public List<Map<String, Object>> getConflicts() {
        return conflicts;
    }

    public void setConflicts(List<Map<String, Object>> conflicts) {
        this.conflicts = conflicts;
    }

    public Map<String, Object> getResultSummary() {
        return resultSummary;
    }

    public void setResultSummary(Map<String, Object> resultSummary) {
        this.resultSummary = resultSummary;
    }
}
