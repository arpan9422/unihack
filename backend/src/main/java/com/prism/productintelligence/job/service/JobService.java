package com.prism.productintelligence.job.service;

import com.prism.productintelligence.enums.JobStatus;
import com.prism.productintelligence.enums.PipelineStage;
import com.prism.productintelligence.common.exception.ResourceNotFoundException;
import com.prism.productintelligence.job.dto.CreateJobRequest;
import com.prism.productintelligence.job.dto.JobResponse;
import com.prism.productintelligence.job.dto.JobStatusResponse;
import com.prism.productintelligence.job.entity.Job;
import com.prism.productintelligence.job.repository.JobRepository;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
import com.prism.productintelligence.ai.client.AiClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.UUID;
import java.time.Instant;

@Service
public class JobService {

    private final JobRepository jobRepository;
    private final ProductRepository productRepository;
    private final AiClient aiClient;

    public JobService(JobRepository jobRepository, ProductRepository productRepository, AiClient aiClient) {
        this.jobRepository = jobRepository;
        this.productRepository = productRepository;
        this.aiClient = aiClient;
    }

    @Transactional
    public JobResponse createJob(UUID productId, CreateJobRequest request) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found"));

        Job job = new Job();
        job.setProductId(product.getId());
        job.setProjectId(product.getProjectId());
        job.setJobType(request.getJobType());
        job.setStatus(JobStatus.QUEUED);
        job.setCurrentStage(PipelineStage.SOURCE_DISCOVERY);
        job.setProgress(0);
        job.setStartedAt(Instant.now());

        job = jobRepository.save(job);
        
        // Also update product's current job
        product.setCurrentJobId(job.getId());
        productRepository.save(product);

        // Dispatch to AI Client asynchronously here
        // Ideally this should happen after the transaction commits, 
        // but for MVP it's acceptable here since Python is async.
        try {
            aiClient.dispatchJob(job, product);
        } catch (Exception e) {
            // Ignore if AI backend is down, we can retry later
        }

        return mapToResponse(job);
    }

    public JobResponse getJob(UUID jobId) {
        Job job = jobRepository.findById(jobId)
                .orElseThrow(() -> new ResourceNotFoundException("Job not found"));
        return mapToResponse(job);
    }

    public JobStatusResponse getJobStatus(UUID jobId) {
        Job job = jobRepository.findById(jobId)
                .orElseThrow(() -> new ResourceNotFoundException("Job not found"));
        JobStatusResponse statusResponse = new JobStatusResponse();
        statusResponse.setJobId(job.getId());
        statusResponse.setStatus(job.getStatus());
        statusResponse.setCurrentStage(job.getCurrentStage());
        statusResponse.setProgress(job.getProgress());
        return statusResponse;
    }

    public void cancelJob(UUID jobId) {
        // TODO: Implement cancel job
    }

    public JobResponse retryJob(UUID jobId) {
        // TODO: Implement retry job
        return new JobResponse();
    }

    private JobResponse mapToResponse(Job job) {
        JobResponse response = new JobResponse();
        response.setId(job.getId());
        response.setProductId(job.getProductId());
        response.setProjectId(job.getProjectId());
        response.setJobType(job.getJobType());
        response.setStatus(job.getStatus());
        response.setCurrentStage(job.getCurrentStage());
        response.setProgress(job.getProgress());
        response.setStartedAt(job.getStartedAt());
        response.setCompletedAt(job.getCompletedAt());
        response.setErrorMessage(job.getErrorMessage());
        response.setCreatedAt(job.getCreatedAt());
        return response;
    }
}
