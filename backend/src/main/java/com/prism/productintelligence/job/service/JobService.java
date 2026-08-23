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
    private final com.prism.productintelligence.storage.S3StorageService s3StorageService;

    public JobService(JobRepository jobRepository, ProductRepository productRepository, AiClient aiClient, com.prism.productintelligence.storage.S3StorageService s3StorageService) {
        this.jobRepository = jobRepository;
        this.productRepository = productRepository;
        this.aiClient = aiClient;
        this.s3StorageService = s3StorageService;
    }

    @Transactional
    public JobResponse createJob(UUID productId, CreateJobRequest request) {
        Product product = productRepository.findById(productId)
                .orElseThrow(() -> new ResourceNotFoundException("Product not found"));
                
        // 1. Dispatch to AI Client asynchronously first to get the job_id
        UUID aiJobId;
        try {
            aiJobId = aiClient.dispatchJob(product);
        } catch (Exception e) {
            throw new RuntimeException("Failed to dispatch job to AI backend", e);
        }

        // 2. Create the job using the returned UUID from the AI service
        Job job = new Job();
        job.setId(aiJobId);
        job.setProductId(product.getId());
        job.setProjectId(product.getProjectId());
        job.setJobType(request.getJobType());
        job.setStatus(JobStatus.QUEUED);
        job.setCurrentStage(PipelineStage.SOURCE_DISCOVERY);
        job.setProgress(0);
        job.setStartedAt(Instant.now());

        job = jobRepository.save(job);
        
        // 3. Update product's current job
        product.setCurrentJobId(job.getId());
        productRepository.save(product);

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
        Job oldJob = jobRepository.findById(jobId)
                .orElseThrow(() -> new ResourceNotFoundException("Job not found"));
        
        try {
            aiClient.retryJob(jobId);
        } catch (Exception e) {
            throw new RuntimeException("Failed to dispatch retry to AI backend", e);
        }
        
        oldJob.setStatus(JobStatus.QUEUED);
        oldJob.setErrorMessage(null);
        oldJob = jobRepository.save(oldJob);
        
        return mapToResponse(oldJob);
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

    public String getPimExport(UUID jobId) {
        Job job = jobRepository.findById(jobId)
                .orElseThrow(() -> new ResourceNotFoundException("Job not found"));
        
        if (job.getStatus() != JobStatus.COMPLETED) {
            throw new RuntimeException("Job is not completed yet.");
        }
        
        String s3Key = "reports/" + job.getProjectId() + "/" + job.getProductId() + "/" + jobId + "/pim_export.json";
        try {
            return s3StorageService.getFileAsString(s3Key);
        } catch (Exception e) {
            throw new RuntimeException("Failed to fetch PIM export from S3: " + e.getMessage(), e);
        }
    }
}
