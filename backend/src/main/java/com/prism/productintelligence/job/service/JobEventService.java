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
        return jobEventRepository.findByJobIdOrderByIdAsc(jobId).stream()
                .map(this::mapToResponse)
                .toList();
    }

    private JobEventResponse mapToResponse(com.prism.productintelligence.job.entity.JobEvent event) {
        JobEventResponse response = new JobEventResponse();
        response.setId(event.getId());
        response.setJobId(event.getJobId());
        response.setEventType(event.getEventType());
        response.setStage(event.getStage());
        response.setProgress(event.getProgress());
        response.setMessage(event.getMessage());
        response.setPayloadJson(event.getPayload());
        response.setCreatedAt(event.getCreatedAt());
        return response;
    }
}
