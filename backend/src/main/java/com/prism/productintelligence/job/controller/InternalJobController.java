package com.prism.productintelligence.job.controller;

import com.prism.productintelligence.enums.JobStatus;
import com.prism.productintelligence.job.dto.InternalJobEventRequest;
import com.prism.productintelligence.job.dto.InternalJobFailedRequest;
import com.prism.productintelligence.job.entity.Job;
import com.prism.productintelligence.job.entity.JobEvent;
import com.prism.productintelligence.job.repository.JobEventRepository;
import com.prism.productintelligence.job.repository.JobRepository;
import com.prism.productintelligence.sse.service.SseService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import java.time.Instant;
import java.util.UUID;

@RestController
@RequestMapping("/internal/jobs")
public class InternalJobController {

    private static final Logger logger = LoggerFactory.getLogger(InternalJobController.class);
    
    private final JobRepository jobRepository;
    private final JobEventRepository jobEventRepository;
    private final SseService sseService;

    public InternalJobController(JobRepository jobRepository, JobEventRepository jobEventRepository, SseService sseService) {
        this.jobRepository = jobRepository;
        this.jobEventRepository = jobEventRepository;
        this.sseService = sseService;
    }

    @PostMapping("/{jobId}/events")
    @Transactional
    public ResponseEntity<Void> receiveJobEvent(@PathVariable UUID jobId, @RequestBody InternalJobEventRequest request) {
        Job job = jobRepository.findById(jobId).orElseThrow();
        
        job.setCurrentStage(request.getStage());
        if (request.getProgress() != null) {
            job.setProgress(request.getProgress());
        }
        if (job.getStatus() == JobStatus.QUEUED) {
            job.setStatus(JobStatus.RUNNING);
        }
        jobRepository.save(job);

        JobEvent event = new JobEvent();
        event.setJobId(jobId);
        event.setEventType(request.getEventType());
        event.setStage(request.getStage());
        event.setProgress(request.getProgress());
        event.setMessage(request.getMessage());
        
        try {
            if (request.getPayload() != null) {
                // simple json serialization
                event.setPayload(new com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(request.getPayload()));
            }
        } catch (Exception e) {
            logger.error("Failed to serialize payload", e);
        }
        
        jobEventRepository.save(event);

        sseService.broadcastJobEvent(jobId, event);

        return ResponseEntity.ok().build();
    }

    @PostMapping("/{jobId}/result")
    @Transactional
    public ResponseEntity<Void> receiveJobResult(@PathVariable UUID jobId, @RequestBody String resultJson) {
        Job job = jobRepository.findById(jobId).orElseThrow();
        
        job.setStatus(JobStatus.COMPLETED);
        job.setProgress(100);
        job.setCompletedAt(Instant.now());
        job.setResultSummary(resultJson); // Store full result for now
        
        jobRepository.save(job);

        // TODO: Parse resultJson and save Attributes, Evidence, and Conflicts

        sseService.broadcastJobCompleted(jobId);

        return ResponseEntity.ok().build();
    }

    @PostMapping("/{jobId}/failed")
    @Transactional
    public ResponseEntity<Void> receiveJobFailed(@PathVariable UUID jobId, @RequestBody InternalJobFailedRequest request) {
        Job job = jobRepository.findById(jobId).orElseThrow();
        
        job.setStatus(JobStatus.FAILED);
        job.setErrorMessage(request.getErrorCode() + ": " + request.getErrorMessage());
        job.setCompletedAt(Instant.now());
        
        jobRepository.save(job);

        sseService.broadcastJobFailed(jobId);

        return ResponseEntity.ok().build();
    }
}
