package com.prism.productintelligence.sse;

import com.prism.productintelligence.job.entity.JobEvent;
import org.springframework.stereotype.Service;

@Service
public class JobEventPublisher {

    private final SseConnectionManager connectionManager;

    public JobEventPublisher(SseConnectionManager connectionManager) {
        this.connectionManager = connectionManager;
    }

    public void publishEvent(JobEvent event) {
        // TODO: Push job event to connected SSE subscribers
    }
}
