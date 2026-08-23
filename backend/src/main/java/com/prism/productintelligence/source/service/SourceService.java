package com.prism.productintelligence.source.service;

import com.prism.productintelligence.source.dto.SourceResponse;
import com.prism.productintelligence.source.repository.SourceRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class SourceService {

    private final SourceRepository sourceRepository;

    public SourceService(SourceRepository sourceRepository) {
        this.sourceRepository = sourceRepository;
    }

    public List<SourceResponse> getProductSources(UUID productId) {
        return sourceRepository.findByProductId(productId).stream()
                .map(this::toResponse)
                .toList();
    }

    private SourceResponse toResponse(com.prism.productintelligence.source.entity.Source source) {
        SourceResponse r = new SourceResponse();
        r.setId(source.getId());
        r.setProductId(source.getProductId());
        r.setSourceUrl(source.getUrl());
        r.setSourceType(source.getSourceType());
        r.setTitle(source.getTitle());
        r.setDomainName(source.getDomainName());
        r.setReliabilityScore(source.getTrustScore() != null ? source.getTrustScore().doubleValue() : null);
        r.setCreatedAt(source.getCreatedAt());
        return r;
    }
}
