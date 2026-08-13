package com.prism.productintelligence.sse;

import org.springframework.stereotype.Service;

import java.util.Map;
import java.util.UUID;

@Service
public class SseConnectionManager {

    // TODO: Maintain active SSE emitters mapped by jobId or clientId
    public void register(UUID jobId) {
    }

    public void remove(UUID jobId) {
    }
}
