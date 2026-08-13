package com.prism.productintelligence.job.service;

import com.prism.productintelligence.job.dto.JobEventResponse;
import com.prism.productintelligence.job.repository.JobEventRepository;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.UUID;

@Service
public class JobEventService {

    private final JobEventRepository jobEventRepository;

    public JobEventService(JobEventRepository jobEventRepository) {
        this.jobEventRepository = jobEventRepository;
    }

    public List<JobEventResponse> getJobEvents(UUID jobId) {
        // TODO: Retrieve job events by job ID
        return List.of();
    }
}
