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
        return attributeRepository.findByProductId(productId).stream()
                .map(this::toResponse)
                .toList();
    }

    private AttributeResponse toResponse(com.prism.productintelligence.attribute.entity.ProductAttribute attr) {
        AttributeResponse r = new AttributeResponse();
        r.setId(attr.getId());
        r.setProductId(attr.getProductId());
        r.setAttributeName(attr.getAttributeName());
        r.setNormalizedName(attr.getNormalizedName());
        r.setValueText(attr.getValueText());
        r.setValueNumber(attr.getValueNumber());
        r.setValueUnit(attr.getValueUnit());
        r.setValueJson(attr.getValueJson());
        r.setStatus(attr.getStatus());
        r.setConfidence(attr.getConfidence());
        r.setValidationStatus(attr.getValidationStatus());
        r.setCreatedAt(attr.getCreatedAt());
        return r;
    }

    public AttributeResponse updateAttribute(UUID attributeId, AttributeUpdateRequest request) {
        // TODO: Implement update attribute
        return new AttributeResponse();
    }
}
