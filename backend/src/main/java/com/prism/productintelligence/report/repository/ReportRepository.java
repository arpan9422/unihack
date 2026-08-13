package com.prism.productintelligence.report.repository;

import com.prism.productintelligence.report.entity.Report;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.UUID;

@Repository
public interface ReportRepository extends JpaRepository<Report, UUID> {
    List<Report> findByProductId(UUID productId);
    List<Report> findByProjectId(UUID projectId);
}
