package com.prism.productintelligence.pipeline;

import com.prism.productintelligence.enums.JobType;

import java.util.Map;
import java.util.UUID;

public class AiPipelineRequest {

    private UUID jobId;
    private UUID productId;
    private UUID projectId;
    private JobType jobType;
    private Map<String, Object> input;

    public UUID getJobId() {
        return jobId;
    }

    public void setJobId(UUID jobId) {
        this.jobId = jobId;
    }

    public UUID getProductId() {
        return productId;
    }

    public void setProductId(UUID productId) {
        this.productId = productId;
    }

    public UUID getProjectId() {
        return projectId;
    }

    public void setProjectId(UUID projectId) {
        this.projectId = projectId;
    }

    public JobType getJobType() {
        return jobType;
    }

    public void setJobType(JobType jobType) {
        this.jobType = jobType;
    }

    public Map<String, Object> getInput() {
        return input;
    }

    public void setInput(Map<String, Object> input) {
        this.input = input;
    }
}
