package com.prism.productintelligence.job.dto;

import com.prism.productintelligence.enums.JobType;

public class CreateJobRequest {

    private JobType jobType = JobType.FULL_ENRICHMENT;

    public JobType getJobType() {
        return jobType;
    }

    public void setJobType(JobType jobType) {
        this.jobType = jobType;
    }
}
