package com.prism.productintelligence.evidence.repository;

import com.prism.productintelligence.evidence.entity.AttributeEvidence;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.UUID;

@Repository
public interface AttributeEvidenceRepository extends JpaRepository<AttributeEvidence, UUID> {
    List<AttributeEvidence> findByAttributeId(UUID attributeId);
}
