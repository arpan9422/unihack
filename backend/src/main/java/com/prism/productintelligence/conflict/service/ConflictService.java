package com.prism.productintelligence.conflict.service;

import com.prism.productintelligence.conflict.dto.ConflictResponse;
import com.prism.productintelligence.conflict.repository.ConflictRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class ConflictService {

    private final ConflictRepository conflictRepository;

    public ConflictService(ConflictRepository conflictRepository) {
        this.conflictRepository = conflictRepository;
    }

    public List<ConflictResponse> getProductConflicts(UUID productId) {
        // TODO: Implement list product conflicts
        return List.of();
    }

    public ConflictResponse getConflict(UUID conflictId) {
        // TODO: Implement get conflict by ID
        return new ConflictResponse();
    }
}
