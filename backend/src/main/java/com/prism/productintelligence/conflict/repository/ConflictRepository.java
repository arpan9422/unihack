package com.prism.productintelligence.conflict.repository;

import com.prism.productintelligence.conflict.entity.Conflict;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.UUID;

@Repository
public interface ConflictRepository extends JpaRepository<Conflict, UUID> {
    List<Conflict> findByProductId(UUID productId);
}
