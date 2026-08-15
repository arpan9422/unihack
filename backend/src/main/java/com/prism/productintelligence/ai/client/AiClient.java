package com.prism.productintelligence.ai.client;

import com.prism.productintelligence.ai.dto.AiJobRequest;
import com.prism.productintelligence.job.entity.Job;
import com.prism.productintelligence.product.entity.Product;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;

@Service
public class AiClient {

    private static final Logger logger = LoggerFactory.getLogger(AiClient.class);
    private final RestClient restClient;
    private final String callbackSecret;

    public AiClient(
            @Value("${ai.backend.url:http://localhost:8000}") String aiBackendUrl,
            @Value("${ai.callback.secret:dev-secret}") String callbackSecret,
            RestClient.Builder restClientBuilder) {
        
        this.restClient = restClientBuilder.baseUrl(aiBackendUrl).build();
        this.callbackSecret = callbackSecret;
    }

    public void dispatchJob(Job job, Product product) {
        AiJobRequest request = new AiJobRequest();
        request.setJobId(job.getId());
        request.setProductId(product.getId());
        request.setProjectId(product.getProjectId());
        request.setJobType(job.getJobType());

        AiJobRequest.ProductInput input = new AiJobRequest.ProductInput();
        input.setProductName(product.getProductName());
        input.setBrand(product.getBrand());
        input.setManufacturer(product.getManufacturer());
        input.setModelNumber(product.getModelNumber());
        input.setCategory(product.getCategory());
        input.setDescription(product.getDescription());
        input.setSkuOrId(product.getSkuOrId());
        
        request.setInput(input);

        logger.info("Dispatching Job {} to AI backend at /internal/ai/jobs", job.getId());

        try {
            // Send the request in a fire-and-forget manner or expect a quick 202 Accepted
            restClient.post()
                    .uri("/internal/ai/jobs")
                    .header("X-Internal-Token", callbackSecret)
                    .body(request)
                    .retrieve()
                    .toBodilessEntity();
            
            logger.info("Successfully dispatched Job {} to AI backend", job.getId());
        } catch (Exception e) {
            logger.error("Failed to dispatch Job {} to AI backend: {}", job.getId(), e.getMessage());
            // In a real app we might retry or set the job to FAILED if the network is down.
            // For now, we log the error. The frontend can manually trigger a retry.
        }
    }
}
