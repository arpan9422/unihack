package com.prism.productintelligence.attribute.service;

import com.prism.productintelligence.attribute.dto.AttributeResponse;
import com.prism.productintelligence.attribute.dto.AttributeUpdateRequest;
import com.prism.productintelligence.attribute.repository.ProductAttributeRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class AttributeService {

    private final ProductAttributeRepository attributeRepository;

    public AttributeService(ProductAttributeRepository attributeRepository) {
        this.attributeRepository = attributeRepository;
    }

    public List<AttributeResponse> getProductAttributes(UUID productId) {
        // TODO: Implement list product attributes
        return List.of();
    }

    public AttributeResponse updateAttribute(UUID attributeId, AttributeUpdateRequest request) {
        // TODO: Implement update attribute
        return new AttributeResponse();
    }
}
