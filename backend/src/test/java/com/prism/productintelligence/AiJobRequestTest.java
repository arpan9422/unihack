package com.prism.productintelligence;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.prism.productintelligence.ai.dto.AiJobRequest;
import java.util.UUID;

public class AiJobRequestTest {
    public static void main(String[] args) throws Exception {
        AiJobRequest req = new AiJobRequest();
        req.setProductId(UUID.randomUUID());
        req.setProjectId(UUID.randomUUID());
        
        AiJobRequest.ProductContext ctx = new AiJobRequest.ProductContext();
        ctx.setProductName("Test");
        req.setProductContext(ctx);
        
        System.out.println(new ObjectMapper().writerWithDefaultPrettyPrinter().writeValueAsString(req));
    }
}
