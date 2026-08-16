package com.prism.productintelligence.job.controller;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.prism.productintelligence.enums.JobStatus;
import com.prism.productintelligence.job.dto.InternalJobEventRequest;
import com.prism.productintelligence.job.dto.InternalJobFailedRequest;
import com.prism.productintelligence.job.entity.Job;
import com.prism.productintelligence.job.entity.JobEvent;
import com.prism.productintelligence.job.repository.JobEventRepository;
import com.prism.productintelligence.job.repository.JobRepository;
import com.prism.productintelligence.job.service.IntelligenceParsingService;
import com.prism.productintelligence.product.entity.Product;
import com.prism.productintelligence.product.repository.ProductRepository;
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
    private final IntelligenceParsingService parsingService;
    private final ProductRepository productRepository;
    private final ObjectMapper objectMapper;

    public InternalJobController(JobRepository jobRepository,
                                 JobEventRepository jobEventRepository,
                                 SseService sseService,
                                 IntelligenceParsingService parsingService,
                                 ProductRepository productRepository,
                                 ObjectMapper objectMapper) {
        this.jobRepository = jobRepository;
        this.jobEventRepository = jobEventRepository;
        this.sseService = sseService;
        this.parsingService = parsingService;
        this.productRepository = productRepository;
        this.objectMapper = objectMapper;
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
                event.setPayload(objectMapper.writeValueAsString(request.getPayload()));
            }
        } catch (Exception e) {
            logger.error("Failed to serialize event payload for job {}", jobId, e);
        }

        jobEventRepository.save(event);
        sseService.broadcastJobEvent(jobId, event);

        return ResponseEntity.ok().build();
    }

    /**
     * Receives the final AI result. The job status update and intelligence parsing
     * happen in a single transaction — if parsing fails the entire operation rolls back,
     * preventing a job from being marked COMPLETED with no intelligence data saved.
     */
    @PostMapping("/{jobId}/result")
    @Transactional
    public ResponseEntity<Void> receiveJobResult(@PathVariable UUID jobId, @RequestBody String resultJson) {
        Job job = jobRepository.findById(jobId).orElseThrow();
        Product product = productRepository.findById(job.getProductId()).orElseThrow();

        // Parse and persist intelligence data FIRST — if it fails, the whole tx rolls back
        parsingService.parseAndSaveResult(job, product, resultJson);

        // Only mark COMPLETED if parsing succeeded
        job.setStatus(JobStatus.COMPLETED);
        job.setProgress(100);
        job.setCompletedAt(Instant.now());
        job.setResultSummary(resultJson);
        jobRepository.save(job);

        // SSE broadcast is outside the transaction — intentional, it's a best-effort notification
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
