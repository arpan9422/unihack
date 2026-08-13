package com.prism.productintelligence.job.dto;

import com.prism.productintelligence.enums.JobStatus;
import com.prism.productintelligence.enums.PipelineStage;

import java.util.UUID;

public class JobStatusResponse {

    private UUID jobId;
    private JobStatus status;
    private PipelineStage currentStage;
    private Integer progress;
    private String errorMessage;

    public UUID getJobId() {
        return jobId;
    }

    public void setJobId(UUID jobId) {
        this.jobId = jobId;
    }

    public JobStatus getStatus() {
        return status;
    }

    public void setStatus(JobStatus status) {
        this.status = status;
    }

    public PipelineStage getCurrentStage() {
        return currentStage;
    }

    public void setCurrentStage(PipelineStage currentStage) {
        this.currentStage = currentStage;
    }

    public Integer getProgress() {
        return progress;
    }

    public void setProgress(Integer progress) {
        this.progress = progress;
    }

    public String getErrorMessage() {
        return errorMessage;
    }

    public void setErrorMessage(String errorMessage) {
        this.errorMessage = errorMessage;
    }
}
