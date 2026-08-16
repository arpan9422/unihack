package com.prism.productintelligence.document.repository;

import com.prism.productintelligence.document.entity.Document;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.UUID;

@Repository
public interface DocumentRepository extends JpaRepository<Document, UUID> {
    List<Document> findBySourceId(UUID sourceId);
    List<Document> findByProductId(UUID productId);
}
