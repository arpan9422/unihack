package com.prism.productintelligence.ai.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import java.util.UUID;

@JsonIgnoreProperties(ignoreUnknown = true)
public class AiJobResponse {
    
    @JsonProperty("job_id")
    private UUID jobId;
    
    @JsonProperty("thread_id")
    private String threadId;
    
    @JsonProperty("status")
    private String status;

    public UUID getJobId() { return jobId; }
    public void setJobId(UUID jobId) { this.jobId = jobId; }
    
    public String getThreadId() { return threadId; }
    public void setThreadId(String threadId) { this.threadId = threadId; }
    
    public String getStatus() { return status; }
    public void setStatus(String status) { this.status = status; }
}
