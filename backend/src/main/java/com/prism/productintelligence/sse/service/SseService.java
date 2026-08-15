package com.prism.productintelligence.sse.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

@Service
public class SseService {

    private static final Logger logger = LoggerFactory.getLogger(SseService.class);
    // Maps jobId to its SseEmitter
    private final Map<UUID, SseEmitter> emitters = new ConcurrentHashMap<>();

    public SseEmitter subscribe(UUID jobId) {
        // Keep connection alive for 1 hour
        SseEmitter emitter = new SseEmitter(3600000L);
        
        emitters.put(jobId, emitter);

        emitter.onCompletion(() -> emitters.remove(jobId));
        emitter.onTimeout(() -> {
            emitter.complete();
            emitters.remove(jobId);
        });
        emitter.onError(e -> {
            emitter.completeWithError(e);
            emitters.remove(jobId);
        });

        // Send an initial connection event
        try {
            emitter.send(SseEmitter.event()
                    .name("INIT")
                    .data("Connected to Job " + jobId + " stream"));
        } catch (IOException e) {
            emitters.remove(jobId);
            emitter.completeWithError(e);
        }

        return emitter;
    }

    public void broadcastJobEvent(UUID jobId, Object event) {
        SseEmitter emitter = emitters.get(jobId);
        if (emitter != null) {
            try {
                emitter.send(SseEmitter.event()
                        .name("JOB_EVENT")
                        .data(event));
            } catch (IOException e) {
                logger.warn("Failed to send JOB_EVENT to {}, removing emitter", jobId);
                emitters.remove(jobId);
            }
        }
    }

    public void broadcastJobCompleted(UUID jobId) {
        SseEmitter emitter = emitters.get(jobId);
        if (emitter != null) {
            try {
                emitter.send(SseEmitter.event()
                        .name("JOB_COMPLETED")
                        .data("Job completed successfully"));
                emitter.complete();
            } catch (IOException e) {
                logger.warn("Failed to send JOB_COMPLETED to {}, removing emitter", jobId);
                emitters.remove(jobId);
            }
        }
    }

    public void broadcastJobFailed(UUID jobId) {
        SseEmitter emitter = emitters.get(jobId);
        if (emitter != null) {
            try {
                emitter.send(SseEmitter.event()
                        .name("JOB_FAILED")
                        .data("Job failed"));
                emitter.complete();
            } catch (IOException e) {
                logger.warn("Failed to send JOB_FAILED to {}, removing emitter", jobId);
                emitters.remove(jobId);
            }
        }
    }
}
