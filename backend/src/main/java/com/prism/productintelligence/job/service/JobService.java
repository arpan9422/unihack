package com.prism.productintelligence.job.service;

import com.prism.productintelligence.job.dto.CreateJobRequest;
import com.prism.productintelligence.job.dto.JobResponse;
import com.prism.productintelligence.job.dto.JobStatusResponse;
import com.prism.productintelligence.job.repository.JobRepository;
import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class JobService {

    private final JobRepository jobRepository;

    public JobService(JobRepository jobRepository) {
        this.jobRepository = jobRepository;
    }

    public JobResponse createJob(UUID productId, CreateJobRequest request) {
        // TODO: Implement job creation
        return new JobResponse();
    }

    public JobResponse getJob(UUID jobId) {
        // TODO: Implement get job by ID
        return new JobResponse();
    }

    public JobStatusResponse getJobStatus(UUID jobId) {
        // TODO: Implement get job status
        return new JobStatusResponse();
    }

    public void cancelJob(UUID jobId) {
        // TODO: Implement cancel job
    }

    public JobResponse retryJob(UUID jobId) {
        // TODO: Implement retry job
        return new JobResponse();
    }
}
