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
        // TODO: Implement list product sources
        return List.of();
    }
}
