package com.prism.productintelligence.job.controller;

import com.prism.productintelligence.common.dto.ApiResponse;
import com.prism.productintelligence.job.dto.CreateJobRequest;
import com.prism.productintelligence.job.dto.JobEventResponse;
import com.prism.productintelligence.job.dto.JobResponse;
import com.prism.productintelligence.job.service.JobEventService;
import com.prism.productintelligence.job.service.JobService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping
public class JobController {

    private final JobService jobService;
    private final JobEventService jobEventService;

    public JobController(JobService jobService, JobEventService jobEventService) {
        this.jobService = jobService;
        this.jobEventService = jobEventService;
    }

    @PostMapping("/api/products/{productId}/jobs")
    @PreAuthorize("@tenantSecurity.canAccessProduct(#productId)")
    public ResponseEntity<ApiResponse<JobResponse>> createJob(@PathVariable UUID productId, @Valid @RequestBody CreateJobRequest request) {
        JobResponse response = jobService.createJob(productId, request);
        return new ResponseEntity<>(ApiResponse.success("Job created successfully", response), HttpStatus.CREATED);
    }

    @GetMapping("/api/jobs/{jobId}")
    @PreAuthorize("@tenantSecurity.canAccessJob(#jobId)")
    public ResponseEntity<ApiResponse<JobResponse>> getJob(@PathVariable UUID jobId) {
        JobResponse response = jobService.getJob(jobId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @GetMapping("/api/jobs/{jobId}/events")
    @PreAuthorize("@tenantSecurity.canAccessJob(#jobId)")
    public ResponseEntity<ApiResponse<List<JobEventResponse>>> getJobEvents(@PathVariable UUID jobId) {
        List<JobEventResponse> response = jobEventService.getJobEvents(jobId);
        return ResponseEntity.ok(ApiResponse.success(response));
    }

    @PostMapping("/api/jobs/{jobId}/retry")
    @PreAuthorize("@tenantSecurity.canAccessJob(#jobId)")
    public ResponseEntity<ApiResponse<JobResponse>> retryJob(@PathVariable UUID jobId) {
        JobResponse response = jobService.retryJob(jobId);
        return ResponseEntity.ok(ApiResponse.success("Job retry initiated", response));
    }

    @GetMapping("/api/jobs/{jobId}/pim")
    @PreAuthorize("@tenantSecurity.canAccessJob(#jobId)")
    public ResponseEntity<String> getJobPim(@PathVariable UUID jobId) {
        String pimJson = jobService.getPimExport(jobId);
        return ResponseEntity.ok()
                .header("Content-Type", "application/json")
                .body(pimJson);
    }

    @PostMapping("/api/jobs/{jobId}/cancel")
    @PreAuthorize("@tenantSecurity.canAccessJob(#jobId)")
    public ResponseEntity<ApiResponse<Void>> cancelJob(@PathVariable UUID jobId) {
        jobService.cancelJob(jobId);
        return ResponseEntity.ok(ApiResponse.success("Job cancelled", null));
    }
}
