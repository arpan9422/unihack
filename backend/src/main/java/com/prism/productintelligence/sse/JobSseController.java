package com.prism.productintelligence.sse;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.UUID;

@RestController
public class JobSseController {

    private final SseConnectionManager connectionManager;

    public JobSseController(SseConnectionManager connectionManager) {
        this.connectionManager = connectionManager;
    }

    @GetMapping("/api/jobs/{jobId}/stream")
    public SseEmitter streamJobEvents(@PathVariable UUID jobId) {
        SseEmitter emitter = new SseEmitter(0L); // Infinite timeout for SSE
        connectionManager.register(jobId);
        emitter.onCompletion(() -> connectionManager.remove(jobId));
        emitter.onTimeout(() -> connectionManager.remove(jobId));
        return emitter;
    }
}
