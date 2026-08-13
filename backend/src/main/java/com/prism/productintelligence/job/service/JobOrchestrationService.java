package com.prism.productintelligence.job.service;

import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
public class JobOrchestrationService {

    public void triggerAiPipeline(UUID jobId) {
        // TODO: Dispatch async job request to AI backend contract
    }
}
