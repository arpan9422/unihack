package com.prism.productintelligence.pipeline;

import org.springframework.stereotype.Service;

@Service
public class AiPipelineClientImpl implements AiPipelineClient {

    @Override
    public boolean startJob(AiPipelineRequest request) {
        // TODO: Dispatch HTTP request to Python AI backend endpoint /internal/ai/jobs
        return true;
    }
}
