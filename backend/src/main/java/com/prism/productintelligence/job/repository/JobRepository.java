package com.prism.productintelligence.job.repository;

import com.prism.productintelligence.job.entity.Job;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.UUID;

@Repository
public interface JobRepository extends JpaRepository<Job, UUID> {
    List<Job> findByProductId(UUID productId);
    List<Job> findByProjectId(UUID projectId);
}
