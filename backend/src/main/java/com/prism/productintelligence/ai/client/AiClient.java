package com.prism.productintelligence.ai.client;

import com.prism.productintelligence.ai.dto.AiJobRequest;
import com.prism.productintelligence.ai.dto.AiJobResponse;
import com.prism.productintelligence.product.entity.Product;
import org.slf4j.Logger;
import java.util.UUID;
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

    public UUID dispatchJob(Product product) {
        AiJobRequest request = new AiJobRequest();
        request.setProductId(product.getId());
        request.setProjectId(product.getProjectId());
        
        AiJobRequest.ProductContext input = new AiJobRequest.ProductContext();
        input.setProductName(product.getProductName());
        input.setBrand(product.getBrand());
        input.setManufacturer(product.getManufacturer());
        input.setModelNumber(product.getModelNumber());
        input.setCategory(product.getCategory());
        input.setDescription(product.getDescription());
        input.setSku(product.getSkuOrId());
        
        request.setProductContext(input);

        logger.info("Dispatching Job for Product {} to AI backend at /jobs", product.getId());
        String jsonBody;
        try {
            jsonBody = new com.fasterxml.jackson.databind.ObjectMapper().writeValueAsString(request);
            logger.info("JSON payload: {}", jsonBody);
        } catch (Exception ex) {
            logger.error("Failed to serialize request: ", ex);
            throw new RuntimeException("Failed to serialize request", ex);
        }

        try {
            java.net.http.HttpClient client = java.net.http.HttpClient.newBuilder()
                    .version(java.net.http.HttpClient.Version.HTTP_1_1)
                    .build();
            java.net.http.HttpRequest httpRequest = java.net.http.HttpRequest.newBuilder()
                    .uri(java.net.URI.create("http://localhost:8000/jobs"))
                    .header("Content-Type", "application/json")
                    .header("Accept", "application/json")
                    .POST(java.net.http.HttpRequest.BodyPublishers.ofString(jsonBody))
                    .build();

            java.net.http.HttpResponse<String> httpResponse = client.send(httpRequest, java.net.http.HttpResponse.BodyHandlers.ofString());
            
            if (httpResponse.statusCode() >= 400) {
                logger.error("AI backend rejected the request. Status: {}, Body: {}", httpResponse.statusCode(), httpResponse.body());
                throw new RuntimeException("Failed to dispatch job to AI backend: " + httpResponse.body());
            }
            
            AiJobResponse response = new com.fasterxml.jackson.databind.ObjectMapper().readValue(httpResponse.body(), AiJobResponse.class);
            
            if (response != null && response.getJobId() != null) {
                logger.info("Successfully dispatched Job to AI backend. Received AI Job ID: {}", response.getJobId());
                return response.getJobId();
            } else {
                throw new RuntimeException("Received null response or jobId from AI service");
            }
        } catch (org.springframework.web.client.RestClientResponseException e) {
            String errorBody = e.getResponseBodyAsString();
            logger.error("AI backend rejected the request. Status: {}, Body: {}", e.getStatusCode(), errorBody);
            throw new RuntimeException("Failed to dispatch job to AI backend: " + errorBody, e);
        } catch (Exception e) {
            logger.error("Failed to dispatch Job to AI backend: {}", e.getMessage(), e);
            throw new RuntimeException("Failed to dispatch job to AI backend", e);
        }
    }

    public AiJobResponse retryJob(UUID jobId) {
        logger.info("Retrying Job {} in AI backend", jobId);
        try {
            java.net.http.HttpClient client = java.net.http.HttpClient.newBuilder()
                    .version(java.net.http.HttpClient.Version.HTTP_1_1)
                    .build();
            java.net.http.HttpRequest httpRequest = java.net.http.HttpRequest.newBuilder()
                    .uri(java.net.URI.create("http://localhost:8000/jobs/" + jobId.toString() + "/retry"))
                    .header("Accept", "application/json")
                    .POST(java.net.http.HttpRequest.BodyPublishers.noBody())
                    .build();

            java.net.http.HttpResponse<String> httpResponse = client.send(httpRequest, java.net.http.HttpResponse.BodyHandlers.ofString());
            
            if (httpResponse.statusCode() >= 400) {
                logger.error("AI backend rejected the retry. Status: {}, Body: {}", httpResponse.statusCode(), httpResponse.body());
                throw new RuntimeException("Failed to retry job in AI backend: " + httpResponse.body());
            }
            
            return new com.fasterxml.jackson.databind.ObjectMapper().readValue(httpResponse.body(), AiJobResponse.class);
        } catch (Exception e) {
            logger.error("Failed to retry Job in AI backend: {}", e.getMessage(), e);
            throw new RuntimeException("Failed to retry job in AI backend", e);
        }
    }
}
